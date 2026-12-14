"""Customer services (contracts/services.md customers.services)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.db.models import DateTimeField, F, Max, OuterRef, QuerySet, Subquery
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone

from customers.constants import ConsentStatus, CustomerSort, DuplicateStatus, MatchedOn
from customers.models import Consent, Customer, DuplicateFlag, Traveller
from customers.normalise import normalise_email, normalise_id, normalise_phone


@dataclass(frozen=True)
class ContactInfo:
    """What we know about a person before they are a customer (lead form or inbound message)."""

    name: str = ""
    phone: str = ""
    email: str = ""
    passport: str = ""
    nid: str = ""
    whatsapp_id: str = ""
    psid: str = ""


@dataclass
class MatchResult:
    """Customers matched per identifier. `single` is set when all matches agree."""

    by_identifier: dict[str, set[Any]] = field(default_factory=dict)

    @property
    def customer_ids(self) -> set[Any]:
        """Every matched customer id."""
        ids: set[Any] = set()
        for found in self.by_identifier.values():
            ids |= found
        return ids

    @property
    def single(self) -> Any:
        """The one matched customer id, or None when there is none or a conflict."""
        ids = self.customer_ids
        return next(iter(ids)) if len(ids) == 1 else None

    @property
    def conflict(self) -> bool:
        """True when identifiers point to different customers."""
        return len(self.customer_ids) > 1


IDENTIFIER_ORDER = ["phone", "whatsapp_id", "psid", "email", "passport", "nid"]


def find_matches(
    phone: str | None = None,
    email: str | None = None,
    passport: str | None = None,
    nid: str | None = None,
    whatsapp_id: str | None = None,
    psid: str | None = None,
) -> MatchResult:
    """Match normalised identifiers against live customers (FR-018). Empty values never match."""
    result = MatchResult()
    base = Customer.objects.filter(merged_into__isnull=True)
    lookups: dict[str, Any] = {}
    if normalise_phone(phone):
        lookups["phone"] = base.filter(primary_phone=normalise_phone(phone))
    if whatsapp_id:
        lookups["whatsapp_id"] = base.filter(whatsapp_id=whatsapp_id.strip())
    if psid:
        lookups["psid"] = base.filter(messenger_psid=psid.strip())
    if normalise_email(email):
        lookups["email"] = base.filter(email=normalise_email(email))
    if normalise_id(passport):
        lookups["passport"] = base.filter(
            travellers__passport_number=normalise_id(passport), travellers__deleted_at__isnull=True
        )
    if normalise_id(nid):
        lookups["nid"] = base.filter(
            travellers__nid_number=normalise_id(nid), travellers__deleted_at__isnull=True
        )
    for key, qs in lookups.items():
        ids = set(qs.values_list("pk", flat=True).distinct())
        if ids:
            result.by_identifier[key] = ids
    return result


MATCHED_ON = {
    "phone": MatchedOn.PHONE,
    "whatsapp_id": MatchedOn.PHONE,
    "psid": MatchedOn.PHONE,
    "email": MatchedOn.EMAIL,
    "passport": MatchedOn.PASSPORT,
    "nid": MatchedOn.NID,
}


def flag_conflicts(result: MatchResult, keep_id: Any) -> list[DuplicateFlag]:
    """Create OPEN duplicate flags between `keep_id` and every other matched customer."""
    flags = []
    for key, ids in result.by_identifier.items():
        for other_id in ids - {keep_id}:
            a, b = sorted([keep_id, other_id], key=str)
            flag, _created = DuplicateFlag.objects.get_or_create(
                customer_a_id=a,
                customer_b_id=b,
                matched_on=MATCHED_ON[key],
                status=DuplicateStatus.OPEN,
            )
            flags.append(flag)
    return flags


def preferred_match(result: MatchResult) -> Any:
    """The customer to link when identifiers conflict: phone first, then the others in order."""
    for key in IDENTIFIER_ORDER:
        ids = result.by_identifier.get(key)
        if ids:
            return sorted(ids, key=str)[0]
    return None


@transaction.atomic
def get_or_create_from_contact(contact: ContactInfo, owner: Any) -> tuple[Customer, bool]:
    """Link to the matching customer or create one; conflicts are flagged, never merged.

    `owner` may be None for an unassigned inbound contact (research R25).
    """
    result = find_matches(
        phone=contact.phone,
        email=contact.email,
        passport=contact.passport,
        nid=contact.nid,
        whatsapp_id=contact.whatsapp_id,
        psid=contact.psid,
    )
    match_id = result.single or preferred_match(result)
    if match_id is not None:
        customer = Customer.objects.select_for_update(of=("self",)).get(pk=match_id)
        if result.conflict:
            flag_conflicts(result, match_id)
        changed = []
        for attr, value in (
            ("whatsapp_id", contact.whatsapp_id),
            ("messenger_psid", contact.psid),
            ("primary_phone", contact.phone),
            ("email", contact.email),
        ):
            if value and not getattr(customer, attr):
                setattr(customer, attr, value)
                changed.append(attr)
        if customer.owner_id is None and owner is not None:
            customer.owner = owner
            changed.append("owner")
        if changed:
            customer.save()
        return customer, False
    customer = Customer.objects.create(
        name=contact.name or contact.phone or contact.email or "Unknown contact",
        primary_phone=contact.phone,
        email=contact.email,
        whatsapp_id=contact.whatsapp_id,
        messenger_psid=contact.psid,
        owner=owner,
    )
    if contact.passport or contact.nid:
        Traveller.objects.create(
            customer=customer,
            full_name=customer.name,
            passport_number=contact.passport,
            nid_number=contact.nid,
        )
    return customer, True


def consent_status(customer: Customer, channel: str) -> str | None:
    """Latest consent status for the channel, or None when never recorded."""
    latest = customer.consents.filter(channel=channel).order_by("-created_at", "-id").first()
    return latest.status if latest else None


def has_consent(customer: Customer, channel: str) -> bool:
    """True when the latest consent row for the channel is GRANTED (FR-008)."""
    return consent_status(customer, channel) == ConsentStatus.GRANTED


def is_withdrawn(customer: Customer, channel: str) -> bool:
    """True when the customer withdrew consent (e.g. sent STOP) on the channel."""
    return consent_status(customer, channel) == ConsentStatus.WITHDRAWN


def record_consent(
    customer: Customer, channel: str, status: str, source: str, by_user: Any = None
) -> Consent:
    """Append a consent row (the latest row wins)."""
    return Consent.objects.create(
        customer=customer, channel=channel, status=status, source=source, recorded_by=by_user
    )


def touch_customer_owner(customer: Customer, user: Any) -> None:
    """Give an unowned customer an owner (used when a conversation is taken or assigned)."""
    if customer.owner_id is None and user is not None:
        customer.owner = user
        customer.save(update_fields=["owner", "updated_at"])


def now() -> Any:
    """Indirection for tests."""
    return timezone.now()


# --------------------------------------------------------------------------- US3: vault, merge, balances


def add_document(
    customer: Customer, file: Any, doc_type: str, traveller: Any = None, by_user: Any = None
) -> Any:
    """Store a file in the customer's vault with the upload view's validation (FR-027)."""
    from django.core.exceptions import ValidationError

    from core.exceptions import DomainError
    from core.validators import read_head, sniff_content_type, validate_document
    from customers.models import CustomerDocument

    try:
        validate_document(file)
    except ValidationError as err:
        raise DomainError("FILE_INVALID", " ".join(err.messages)) from err
    if traveller is not None and traveller.customer_id != customer.pk:
        raise DomainError("TRAVELLER_MISMATCH", "The traveller belongs to another customer.")
    return CustomerDocument.objects.create(
        customer=customer,
        traveller=traveller,
        doc_type=doc_type,
        file=file,
        original_name=(getattr(file, "name", "") or "document")[:255],
        content_type=sniff_content_type(read_head(file)) or "",
        size_bytes=getattr(file, "size", 0) or 0,
        uploaded_by=by_user,
    )


@transaction.atomic
def create_opening_balance(
    customer: Customer, direction: str, amount: Any, as_of: Any, note: str, by_user: Any
) -> Any:
    """Enter an old due as the first customer-ledger row (FR-026a, research R18)."""
    from core.exceptions import DomainError
    from core.money import to_money
    from customers.models import CustomerOpeningBalance

    from django.utils.dateparse import parse_date

    value = to_money(amount)
    if isinstance(as_of, str):
        as_of = parse_date(as_of)
    if value <= 0 or as_of is None:
        raise DomainError("AMOUNT_INVALID", "Enter an amount above zero and an as-of date.")
    if CustomerOpeningBalance.objects.filter(customer=customer).exists():
        raise DomainError(
            "OPENING_BALANCE_EXISTS", "This customer already has an opening balance.", 409
        )
    return CustomerOpeningBalance.objects.create(
        customer=customer,
        direction=direction,
        amount=value,
        as_of_date=as_of,
        note=note,
        created_by=by_user,
    )


@transaction.atomic
def merge_customers(survivor: Customer, duplicate: Customer, by_user: Any) -> Customer:
    """Move everything from `duplicate` to `survivor`, then soft-delete the duplicate (research R12)."""
    from django.apps import apps

    from audit.constants import AuditAction
    from audit.services import record
    from core.exceptions import DomainError
    from customers.models import CustomerOpeningBalance, Traveller

    if survivor.pk == duplicate.pk:
        raise DomainError("SAME_CUSTOMER", "Choose two different customers.")
    survivor = Customer.objects.select_for_update(of=("self",)).get(pk=survivor.pk)
    duplicate = Customer.objects.select_for_update(of=("self",)).get(pk=duplicate.pk)
    moves = [
        ("crm.Lead", "customer"),
        ("crm.FollowUp", "customer"),
        ("messaging.Interaction", "customer"),
        ("messaging.Conversation", "customer"),
        ("messaging.OutboundMessage", "customer"),
        ("customers.CustomerDocument", "customer"),
        ("customers.Consent", "customer"),
        ("sales.Invoice", "customer"),
        ("sales.Payment", "customer"),
        ("sales.CustomerRefundPayout", "customer"),
    ]
    moved: dict[str, int] = {}
    for label, fk_name in moves:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        manager = getattr(model, "all_objects", model.objects)
        moved[label] = manager.filter(**{fk_name: duplicate}).update(**{fk_name: survivor})
    moved["customers.Traveller"] = Traveller.all_objects.filter(customer=duplicate).update(
        customer=survivor
    )
    dup_balance = CustomerOpeningBalance.objects.filter(customer=duplicate).first()
    if dup_balance is not None:
        if CustomerOpeningBalance.objects.filter(customer=survivor).exists():
            raise DomainError(
                "OPENING_BALANCE_CONFLICT",
                "Both customers have an opening balance; settle one first.",
                409,
            )
        dup_balance.customer = survivor
        dup_balance.save(update_fields=["customer", "updated_at"])
    for attr in (
        "primary_phone",
        "email",
        "whatsapp_id",
        "messenger_psid",
        "date_of_birth",
        "anniversary",
        "address",
    ):
        if not getattr(survivor, attr) and getattr(duplicate, attr):
            setattr(survivor, attr, getattr(duplicate, attr))
    if survivor.owner_id is None and duplicate.owner_id:
        survivor.owner_id = duplicate.owner_id
    survivor.save()
    duplicate.merged_into = survivor
    duplicate.save(update_fields=["merged_into", "updated_at"])
    duplicate.soft_delete(by_user)
    DuplicateFlag.objects.filter(status=DuplicateStatus.OPEN).filter(
        models_q(customer_a=duplicate) | models_q(customer_b=duplicate)
    ).update(status=DuplicateStatus.MERGED, resolved_by=by_user, resolved_at=timezone.now())
    record(
        by_user,
        AuditAction.MERGE,
        survivor,
        {
            "merged": [str(duplicate.pk), str(survivor.pk)],
            **{k: [0, v] for k, v in moved.items() if v},
        },
    )
    return survivor


def models_q(**kwargs: Any) -> Any:
    """Shortcut for Q objects."""
    from django.db.models import Q

    return Q(**kwargs)


def resolve_not_duplicate(flag: DuplicateFlag, by_user: Any) -> DuplicateFlag:
    """Close a duplicate flag as 'not a duplicate'."""
    flag.status = DuplicateStatus.NOT_DUPLICATE
    flag.resolved_by = by_user
    flag.resolved_at = timezone.now()
    flag.save()
    return flag


def customers_with_passport_expiring(within_months: int, today: Any = None) -> Any:
    """Travellers whose passport expires within the warning window (and has not expired)."""
    from core.dates import add_months

    today = today or timezone.localdate()
    limit = add_months(today, within_months)
    return (
        Traveller.objects.filter(
            passport_expiry_date__isnull=False,
            passport_expiry_date__gte=today,
            passport_expiry_date__lte=limit,
            customer__deleted_at__isnull=True,
        )
        .select_related("customer__owner")
        .order_by("passport_expiry_date")
    )


def passport_expiry_alerts(today: Any = None) -> int:
    """Alert each owner once per traveller passport entering the warning window (FR-027)."""
    from company.services import get_settings
    from core.constants import NotificationKind
    from core.models import Notification
    from core.services import notify

    count = 0
    for traveller in customers_with_passport_expiring(
        get_settings().passport_warning_months, today
    ):
        owner = traveller.customer.owner
        key = f"passport:{traveller.pk}:{traveller.passport_expiry_date}"
        if owner is None or Notification.objects.filter(dedupe_key=key).exists():
            continue
        expiry = f"{traveller.passport_expiry_date:%d %b %Y}"
        text = f"Passport of {traveller.full_name} ({traveller.customer}) expires on {expiry}"
        if notify(
            owner,
            NotificationKind.PASSPORT_EXPIRY,
            text,
            f"/customers/{traveller.customer_id}/",
            key,
        ):
            count += 1
    return count


# Records whose newest time counts as activity on the customer (reverse relation paths, so this
# app doesn't import the other apps' models). Messages, calls and notes use when they happened.
ACTIVITY_PATHS = (
    "interactions__occurred_at",
    "invoices__updated_at",
    "payments__updated_at",
    "refund_payouts__updated_at",
    "leads__updated_at",
    "follow_ups__updated_at",
    "service_cases__updated_at",
    "travellers__updated_at",
    "documents__updated_at",
)

SORT_ORDERS: dict[str, tuple[str, ...]] = {
    CustomerSort.ACTIVITY: ("-last_activity", "name"),
    CustomerSort.NAME: ("name", "-created_at"),
    CustomerSort.NAME_DESC: ("-name", "-created_at"),
    CustomerSort.NEWEST: ("-created_at", "name"),
    CustomerSort.OLDEST: ("created_at", "name"),
}


def _latest(path: str) -> Coalesce:
    """Newest `path` time for the outer customer, else the customer's own last edit."""
    sub = Customer.all_objects.filter(pk=OuterRef("pk")).annotate(t=Max(path)).values("t")
    return Coalesce(Subquery(sub, output_field=DateTimeField()), F("updated_at"))


def with_last_activity(qs: QuerySet[Customer]) -> QuerySet[Customer]:
    """Annotate `last_activity`: the latest edit of the customer or anything linked to them.

    Calculated on read, not stored, so it can't drift from the records it comes from. Each part
    falls back to `updated_at` because SQLite's MAX() returns NULL when any argument is NULL.
    """
    return qs.annotate(
        last_activity=Greatest(F("updated_at"), *(_latest(path) for path in ACTIVITY_PATHS))
    )


def sort_customers(qs: QuerySet[Customer], sort: str) -> QuerySet[Customer]:
    """Order customers by a `CustomerSort` value; unknown values fall back to recent activity."""
    if sort not in SORT_ORDERS:
        sort = CustomerSort.ACTIVITY
    if sort == CustomerSort.ACTIVITY:
        qs = with_last_activity(qs)
    return qs.order_by(*SORT_ORDERS[sort])


def service_history(customer: Customer, user: Any = None) -> list[Any]:
    """Bookings across all service lines with their current status (FR-025)."""
    try:
        from sales.services import lines_for_customer
    except ImportError:  # pragma: no cover - sales not installed
        return []
    return list(lines_for_customer(customer))


def due_for_repeat(service_type: str, travel_month: Any, user: Any) -> list[dict[str, Any]]:
    """Customers who travelled with `service_type` in `travel_month` (FR-029), with owner and consent."""
    from sales.services import repeat_candidates

    rows = list(repeat_candidates(service_type, travel_month, user))
    ids = {row.invoice.customer_id for row in rows}
    latest: dict[Any, dict[str, str]] = {}
    for consent in Consent.objects.filter(customer_id__in=ids).order_by(
        "customer_id", "channel", "-created_at", "-id"
    ):
        latest.setdefault(consent.customer_id, {}).setdefault(consent.channel, consent.status)
    result = []
    for line in rows:
        customer = line.invoice.customer
        result.append(
            {
                "line": line,
                "customer": customer,
                "owner": customer.owner,
                "consent": latest.get(customer.pk, {}),
            }
        )
    return result
