"""Seed data shared by `seed_release1`: the nine roles, their permissions and data levels (research R3).

Permissions are listed as `app_label.codename`, or `app_label.*` for every permission of an app.
Only permissions that exist are granted, so the table can name apps from later stories.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import Group, Permission

from core.constants import DataLevel as L
from core.constants import Module as M

SALES_EXEC_PERMS = [
    "crm.view_lead",
    "crm.add_lead",
    "crm.change_lead",
    "crm.view_followup",
    "crm.add_followup",
    "crm.change_followup",
    "customers.view_customer",
    "customers.add_customer",
    "customers.change_customer",
    "customers.view_traveller",
    "customers.add_traveller",
    "customers.change_traveller",
    "customers.add_customerdocument",
    "customers.view_customerdocument",
    "customers.change_customerdocument",
    "messaging.view_conversation",
    "messaging.add_interaction",
    "sales.view_invoice",
    "sales.add_invoice",
    "sales.change_invoice",
    "sales.delete_invoice",
    "sales.view_payment",
    "sales.add_payment",
    "sales.view_linerefund",
    "sales.request_refund",
    "sales.reissue_invoiceline",
]
SALES_MANAGER_PERMS = SALES_EXEC_PERMS + [
    "crm.assign_lead",
    "crm.reopen_lead",
    "crm.delete_lead",
    "crm.view_assignmentrule",
    "crm.add_assignmentrule",
    "crm.change_assignmentrule",
    "crm.view_lossreason",
    "crm.add_lossreason",
    "crm.change_lossreason",
    "crm.view_leadsource",
    "crm.add_leadsource",
    "crm.change_leadsource",
    "crm.view_campaigntag",
    "crm.add_campaigntag",
    "crm.change_campaigntag",
    "customers.merge_customer",
    "customers.view_identity_documents",
    "customers.delete_customerdocument",
    "messaging.view_unassigned_conversation",
    "sales.approve_refund",
    "sales.approve_discount",
    "sales.cancel_invoice",
    "sales.add_customerrefundpayout",
]
ACCOUNTS_PERMS = [
    "customers.view_customer",
    "customers.add_customeropeningbalance",
    "sales.view_invoice",
    "sales.view_payment",
    "sales.add_payment",
    "sales.view_linerefund",
    "sales.approve_refund",
    "sales.add_customerrefundpayout",
    "sales.view_cost_price",
    "sales.change_invoiceline",
    "sales.cancel_invoice",
    "vendors.*",
    "finance.*",
]
VENDOR_MANAGER_PERMS = [
    "vendors.*",
    "sales.view_invoice",
    "sales.view_cost_price",
    "sales.change_invoiceline",
    "sales.view_linerefund",
    "sales.view_serviceitem",
    "finance.view_moneyaccount",
]
SUPPORT_PERMS = [
    "crm.view_lead",
    "crm.add_lead",
    "crm.view_followup",
    "crm.add_followup",
    "crm.change_followup",
    "customers.view_customer",
    "customers.add_customer",
    "customers.change_customer",
    "customers.view_traveller",
    "customers.add_customerdocument",
    "customers.view_customerdocument",
    "customers.change_customerdocument",
    "messaging.view_conversation",
    "messaging.add_interaction",
    "messaging.view_unassigned_conversation",
    "sales.view_invoice",
    "sales.view_payment",
]
OPERATIONS_PERMS = [
    "customers.view_customer",
    "customers.change_customer",
    "customers.view_traveller",
    "customers.change_traveller",
    "customers.view_identity_documents",
    "customers.add_customerdocument",
    "customers.view_customerdocument",
    "customers.change_customerdocument",
    "customers.delete_customerdocument",
    "sales.view_invoice",
    "messaging.view_conversation",
    "messaging.add_interaction",
]
OPS_SELLER_PERMS = [
    "operations.view_servicecase",
    "operations.change_servicecase",
    "operations.view_flightsegment",
    "operations.add_flightsegment",
    "operations.delete_flightsegment",
    "operations.view_casedocument",
    "operations.change_casedocument",
    "operations.view_task",
    "operations.add_task",
    "operations.change_task",
]
SALES_EXEC_PERMS += OPS_SELLER_PERMS
SALES_MANAGER_PERMS += OPS_SELLER_PERMS
COUNTRY_PERMS = ["core.view_country", "core.add_country", "core.change_country"]
OPERATIONS_PERMS += ["operations.*", "vendors.view_vendor", *COUNTRY_PERMS]
SUPPORT_PERMS += ["operations.view_servicecase", "operations.view_casedocument"]
ACCOUNTS_PERMS += [
    "operations.view_servicecase",
    "investments.view_loan",
    "investments.add_loan",
    "investments.change_loan",
    "investments.view_loaninstalment",
    "investments.change_loaninstalment",
]

KNOWLEDGE_READ = ["knowledge.view_knowledgearticle"]
KNOWLEDGE_EDIT = ["knowledge.*"]
SALES_EXEC_PERMS += KNOWLEDGE_READ
SALES_MANAGER_PERMS += KNOWLEDGE_EDIT
OPERATIONS_PERMS += KNOWLEDGE_EDIT
SUPPORT_PERMS += KNOWLEDGE_READ
ACCOUNTS_PERMS += KNOWLEDGE_READ
VENDOR_MANAGER_PERMS += KNOWLEDGE_READ

ALL_APPS = [
    "company",
    "users",
    "audit",
    "customers",
    "crm",
    "messaging",
    "vendors",
    "sales",
    "finance",
    "hr",
    "operations",
    "investments",
    "knowledge",
]

HR_PERMS = [
    "hr.*",
    *KNOWLEDGE_READ,
    "users.view_user",
    "finance.view_moneyaccount",
]

ROLES: list[dict[str, Any]] = [
    {
        "name": "Management/Owner",
        "perms": [f"{app}.*" for app in ALL_APPS] + COUNTRY_PERMS,
        "exclude": ["users.reset_password"],
        "levels": {m: L.COMPANY for m in M.values},
        "discount": "100",
    },
    {
        "name": "Sales Manager",
        "perms": SALES_MANAGER_PERMS,
        "levels": {M.CRM: L.TEAM, M.CUSTOMERS: L.TEAM, M.SALES: L.TEAM, M.OPERATIONS: L.TEAM},
        "discount": "15",
    },
    {
        "name": "Sales Executive",
        "perms": SALES_EXEC_PERMS,
        "levels": {M.CRM: L.OWN, M.CUSTOMERS: L.OWN, M.SALES: L.OWN, M.OPERATIONS: L.OWN},
        "discount": "5",
    },
    {
        "name": "Operations Officer",
        "perms": OPERATIONS_PERMS,
        "levels": {
            M.CUSTOMERS: L.COMPANY,
            M.SALES: L.COMPANY,
            M.CRM: L.COMPANY,
            M.OPERATIONS: L.COMPANY,
        },
        "discount": "0",
    },
    {
        "name": "Accounts Officer",
        "perms": ACCOUNTS_PERMS,
        "levels": {
            M.SALES: L.COMPANY,
            M.CUSTOMERS: L.COMPANY,
            M.VENDORS: L.COMPANY,
            M.FINANCE: L.COMPANY,
            M.OPERATIONS: L.COMPANY,
        },
        "discount": "0",
    },
    {
        "name": "Vendor Manager",
        "perms": VENDOR_MANAGER_PERMS,
        "levels": {M.VENDORS: L.COMPANY, M.SALES: L.COMPANY},
        "discount": "0",
    },
    {
        "name": "HR Officer",
        "perms": HR_PERMS,
        "levels": {M.USERS: L.COMPANY},
        "discount": "0",
    },
    {
        "name": "Customer Support",
        "perms": SUPPORT_PERMS,
        "levels": {
            M.CRM: L.COMPANY,
            M.CUSTOMERS: L.COMPANY,
            M.SALES: L.COMPANY,
            M.OPERATIONS: L.COMPANY,
        },
        "discount": "0",
    },
    {"name": "Investor", "perms": [], "levels": {}, "discount": "0"},
]


def resolve_permissions(specs: list[str], exclude: list[str] | None = None) -> list[Permission]:
    """Turn `app.codename` / `app.*` specs into existing Permission rows."""
    found: dict[int, Permission] = {}
    for spec in specs:
        app_label, codename = spec.split(".")
        qs = Permission.objects.filter(content_type__app_label=app_label)
        if codename != "*":
            qs = qs.filter(codename=codename)
        for perm in qs:
            found[perm.pk] = perm
    for spec in exclude or []:
        app_label, codename = spec.split(".")
        for perm in Permission.objects.filter(content_type__app_label=app_label, codename=codename):
            found.pop(perm.pk, None)
    return list(found.values())


def seed_roles() -> dict[str, Any]:
    """Create or update the nine roles; returns them by name."""
    from users.models import Role, RoleModuleScope

    roles = {}
    for spec in ROLES:
        group, _ = Group.objects.get_or_create(name=f"role:{spec['name']}")
        role, _ = Role.objects.get_or_create(
            name=spec["name"],
            defaults={
                "group": group,
                "is_system": True,
                "discount_limit_percent": spec["discount"],
            },
        )
        group.permissions.set(resolve_permissions(spec["perms"], spec.get("exclude")))
        for module, level in spec["levels"].items():
            RoleModuleScope.objects.update_or_create(
                role=role, module=module, defaults={"data_level": level}
            )
        roles[spec["name"]] = role
    return roles


TEMPLATES: list[tuple[str, str, str, str, str]] = [
    # key, channel, subject, body, whatsapp template name
    (
        "INVOICE",
        "WHATSAPP",
        "",
        "Dear {customer_name}, your invoice {number} for {total} is ready: {link}",
        "invoice_ready_v1",
    ),
    ("INVOICE", "SMS", "", "{company}: invoice {number}, total {total}. View: {link}", ""),
    (
        "INVOICE",
        "EMAIL",
        "Invoice {number} from {company}",
        "Dear {customer_name},\n\nYour invoice {number} for {total} is ready.\n"
        "View it here: {link}\n\nThank you,\n{company}",
        "",
    ),
    (
        "RECEIPT",
        "WHATSAPP",
        "",
        "Dear {customer_name}, we received {amount}. Receipt {number}: {link}",
        "receipt_v1",
    ),
    ("RECEIPT", "SMS", "", "{company}: received {amount}. Receipt {number}: {link}", ""),
    (
        "RECEIPT",
        "EMAIL",
        "Receipt {number} from {company}",
        "Dear {customer_name},\n\nThank you for your payment of {amount}.\nReceipt: {link}\n\n{company}",
        "",
    ),
    (
        "REFUND_NOTE",
        "WHATSAPP",
        "",
        "Dear {customer_name}, refund note {number} for {amount}: {link}",
        "refund_note_v1",
    ),
    ("REFUND_NOTE", "SMS", "", "{company}: refund {number} of {amount}. {link}", ""),
    (
        "REFUND_NOTE",
        "EMAIL",
        "Refund note {number} from {company}",
        "Dear {customer_name},\n\nYour refund note {number} for {amount}: {link}\n\n{company}",
        "",
    ),
    (
        "REISSUE_NOTICE",
        "WHATSAPP",
        "",
        "Dear {customer_name}, your booking on invoice {number} was reissued. Charge: {charge}. {link}",
        "reissue_notice_v1",
    ),
    (
        "REISSUE_NOTICE",
        "SMS",
        "",
        "{company}: invoice {number} reissued, charge {charge}. {link}",
        "",
    ),
    (
        "DOCUMENT_READY",
        "WHATSAPP",
        "",
        "Dear {customer_name}, your {document} is ready: {link}",
        "document_ready_v1",
    ),
    ("DOCUMENT_READY", "SMS", "", "{company}: your {document} is ready: {link}", ""),
    (
        "DOCUMENT_READY",
        "EMAIL",
        "Your {document} from {company}",
        "Dear {customer_name},\n\nYour {document} is ready: {link}\n\n{company}",
        "",
    ),
    (
        "PASSPORT_EXPIRY",
        "WHATSAPP",
        "",
        "Dear {customer_name}, the passport of {traveller} expires on {expiry_date}. Contact {company} to renew.",
        "passport_expiry_v1",
    ),
    (
        "BIRTHDAY",
        "WHATSAPP",
        "",
        "Happy birthday, {customer_name}! Warm wishes from {company}.",
        "birthday_v1",
    ),
    ("BIRTHDAY", "SMS", "", "Happy birthday, {customer_name}! Warm wishes from {company}.", ""),
    (
        "ANNIVERSARY",
        "WHATSAPP",
        "",
        "Happy anniversary, {customer_name}! Best wishes from {company}.",
        "anniversary_v1",
    ),
    (
        "ANNIVERSARY",
        "SMS",
        "",
        "Happy anniversary, {customer_name}! Best wishes from {company}.",
        "",
    ),
    (
        "FOLLOW_UP",
        "WHATSAPP",
        "",
        "Hello {customer_name}, this is {staff_name} from {company}. Can we help with your travel plans?",
        "follow_up_v1",
    ),
    (
        "CASE_UPDATE",
        "WHATSAPP",
        "",
        'Dear {customer_name}, update on your {service} ({number}): it is now at "{stage}". '
        "{staff_name}, {company}",
        "case_update_v1",
    ),
    (
        "CASE_UPDATE",
        "SMS",
        "",
        "{company}: your {service} ({number}) is now at {stage}.",
        "",
    ),
    (
        "CASE_UPDATE",
        "EMAIL",
        "Update on your {service} ({number})",
        'Dear {customer_name},\n\nYour {service} ({number}) is now at the "{stage}" stage.\n\n'
        "{staff_name}\n{company}",
        "",
    ),
]


def seed_templates() -> int:
    """Create the English message templates (existing ones are left as staff edited them)."""
    from company.models import MessageTemplate

    created = 0
    for key, channel, subject, body, wa_name in TEMPLATES:
        _obj, was_created = MessageTemplate.objects.get_or_create(
            key=key,
            channel=channel,
            defaults={"subject": subject, "body": body, "whatsapp_template_name": wa_name},
        )
        created += int(was_created)
    return created
