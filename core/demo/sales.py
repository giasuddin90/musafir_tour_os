"""Demo invoices, customer payments, vendor costs, reissues and refunds."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from core.demo import data, ops
from core.demo.context import DemoContext
from core.demo.people import Story

# How customers pay (method, money-account key, weight).
METHODS = [("CASH", "cash", 35), ("BKASH", "bkash", 25), ("BANK_TRANSFER", "bank", 40)]


def raise_invoice(ctx: DemoContext, story: Story) -> None:
    """Draft and confirm the invoice (the lead turns WON), sometimes with an advance payment."""
    from sales.services import confirm_invoice, price_invoice, save_draft

    rng = ctx.rng
    seller = story.seller
    today = ctx.timeline.now.date() if ctx.timeline.now else ctx.start
    raw_lines = [
        {
            "service_item": ctx.services.get(line.service_type),
            "service_type": line.service_type,
            "description": line.description,
            "details": line.details,
            "travel_date": line.travel_date,
            "quantity": line.quantity,
            "unit_price": line.unit_price,
            "discount": line.discount,
            "vendor": ctx.vendors[line.vendor_key],
        }
        for line in story.lines
    ]
    instalments = []
    due = min(today + dt.timedelta(days=rng.randint(3, 14)), story.travel_date)
    if story.service == "HAJJ_UMRAH" and (story.travel_date - today).days > 45:
        total = price_invoice(story.customer, raw_lines, seller).total
        first = data.round_to(float(total) * 0.4, 1000)
        second = data.round_to(float(total) * 0.3, 1000)
        instalments = [
            {"due_date": today, "amount": first},
            {"due_date": today + dt.timedelta(days=20), "amount": second},
            {"due_date": today + dt.timedelta(days=40), "amount": total - first - second},
        ]
        due = today + dt.timedelta(days=40)
    draft = save_draft(
        {
            "customer": story.customer,
            "lead": story.lead,
            "issue_date": today,
            "due_date": max(due, today),
            "lines": raw_lines,
            "instalments": instalments,
        },
        seller,
    )
    payment = None
    roll = rng.random()
    if roll < 0.75:
        total = price_invoice(story.customer, raw_lines, seller).total
        share = 1.0 if roll < 0.2 else rng.uniform(0.3, 0.6)
        payment = _payment_data(ctx, story, data.round_to(float(total) * share, 100), today)
    invoice, _received = confirm_invoice(draft, seller, payment=payment)
    story.invoice = invoice
    story.invoice_lines = list(invoice.lines.order_by("position"))
    ctx.counts["invoices"] += 1
    if payment:
        ctx.counts["payments"] += 1
    _schedule_after_sale(ctx, story)


def _payment_data(ctx: DemoContext, story: Story, amount: Decimal, day: dt.date) -> dict[str, Any]:
    method, key = data.pick(ctx.rng, [((m, k), w) for m, k, w in METHODS])
    return {
        "amount": amount,
        "method": method,
        "receiving_account": ctx.account(key, story.seller.branch),
        "reference": "" if method == "CASH" else ctx.reference("TRX" if key == "bkash" else "CBL"),
        "received_on": day,
    }


def _schedule_after_sale(ctx: DemoContext, story: Story) -> None:
    rng = ctx.rng
    late_cost = rng.random() < 0.08  # a few lines wait for their vendor cost
    ctx.timeline.at(
        ctx.later(120, 288) if late_cost else ctx.later(1, 30),
        ctx.users["vendors"],
        lambda: enter_vendor_costs(ctx, story),
    )
    _schedule_payment(ctx, story, first=True)
    ops.schedule_cases(ctx, story)
    lead_days = (story.travel_date - ctx.timeline.now.date()).days if ctx.timeline.now else 0
    first = story.invoice_lines[0]
    if not late_cost and lead_days > 10 and rng.random() < 0.07:
        ctx.timeline.at(
            ctx.later(72, 24 * min(lead_days - 3, 25)),
            story.seller,
            lambda: _request_refund(ctx, story),
        )
    elif first.service_type == "AIR_TICKET" and lead_days > 7 and rng.random() < 0.06:
        ctx.timeline.at(
            ctx.later(48, 24 * (lead_days - 2)), story.seller, lambda: _reissue(ctx, story)
        )


def enter_vendor_costs(ctx: DemoContext, story: Story) -> None:
    """The vendor manager fills in what each vendor charged (sales staff cannot see costs)."""
    from sales.services import set_vendor_cost

    for line, plan in zip(story.invoice_lines, story.lines):
        line.refresh_from_db()
        if line.vendor_cost is not None or line.vendor is None:
            continue
        set_vendor_cost(
            line, line.vendor, plan.vendor_cost, ctx.reference("VR-"), None, ctx.users["vendors"]
        )


def _schedule_payment(ctx: DemoContext, story: Story, first: bool = False) -> None:
    """Most customers pay the rest within a month; some leave a balance."""
    rng = ctx.rng
    chance = 0.9 if first else 0.6
    if rng.random() < chance:
        ctx.timeline.at(ctx.later(24, 24 * 25), story.seller, lambda: _collect(ctx, story))


def _collect(ctx: DemoContext, story: Story) -> None:
    from sales.amounts import invoice_totals
    from sales.services import record_payment

    rng = ctx.rng
    balance = invoice_totals(story.invoice).balance_due
    if balance <= 0:
        return
    full = rng.random() < 0.75
    amount = (
        balance
        if full
        else max(data.round_to(float(balance) * rng.uniform(0.3, 0.7), 100), Decimal("100"))
    )
    amount = min(amount, balance)
    today = ctx.timeline.now.date() if ctx.timeline.now else ctx.start
    record_payment(
        story.customer,
        _payment_data(ctx, story, amount, today),
        [{"invoice": story.invoice, "amount": amount}],
        story.seller,
    )
    ctx.counts["payments"] += 1
    if not full:
        _schedule_payment(ctx, story)


def _approver(ctx: DemoContext, requester: Any) -> Any:
    manager = ctx.users["salesmanager"]
    return ctx.users["owner"] if requester.pk == manager.pk else manager


def _request_refund(ctx: DemoContext, story: Story) -> None:
    from sales.amounts import line_amounts
    from sales.services import request_refund

    rng = ctx.rng
    line = story.invoice_lines[0]
    line.refresh_from_db()
    if line.vendor_cost is None:
        return
    amounts = line_amounts(line)
    vendor_refund = data.round_to(float(amounts.current_vendor_cost) * rng.uniform(0.5, 0.85), 10)
    charge = data.round_to(float(amounts.current_gross) * rng.uniform(0.05, 0.15), 100)
    refunds = request_refund(
        [line],
        {
            "reason": rng.choice(data.REFUND_REASONS),
            "vendor_refund_amount": min(vendor_refund, amounts.current_vendor_cost),
            "refund_charge": min(charge, amounts.current_gross),
        },
        story.seller,
    )
    ctx.counts["refunds"] += 1
    refund = refunds[0]
    approver = _approver(ctx, story.seller)
    reject = rng.random() < 0.12

    def decide() -> None:
        from sales.services import approve_refund, reject_refund

        if reject:
            reject_refund(refund, "The fare rules do not allow a refund.", approver)
            return
        approved = approve_refund(refund, approver)
        _settle_refund(ctx, story, approved)

    ctx.timeline.at(ctx.later(2, 30), approver, decide)


def _settle_refund(ctx: DemoContext, story: Story, refund: Any) -> None:
    """Pay the customer back or keep it as credit; collect the vendor's refund later."""
    rng = ctx.rng
    accounts = ctx.users["accounts"]
    if refund.customer_settlement == "PENDING":
        if rng.random() < 0.65:

            def pay_out() -> None:
                from sales.services import pay_out_customer_refund

                today = ctx.timeline.now.date() if ctx.timeline.now else ctx.start
                pay_out_customer_refund(
                    story.customer,
                    refund.customer_refund_amount,
                    {
                        "method": "BANK_TRANSFER",
                        "paying_account": ctx.accounts["bank"],
                        "reference": ctx.reference("CBL"),
                        "paid_on": today,
                    },
                    accounts,
                    refund=refund,
                )

            ctx.timeline.at(ctx.later(24, 120), accounts, pay_out)
        else:
            from sales.services import keep_refund_as_credit

            keep_refund_as_credit(refund, accounts)
    if refund.vendor_refund_status == "PENDING":
        received = rng.random() < 0.7

        def settle() -> None:
            from vendors.services import settle_vendor_refund

            today = ctx.timeline.now.date() if ctx.timeline.now else ctx.start
            settle_vendor_refund(
                refund,
                "RECEIVED" if received else "ADJUSTED",
                {
                    "method": "BANK_TRANSFER",
                    "account": ctx.accounts["bank"],
                    "reference": ctx.reference("CBL"),
                    "settled_on": today,
                },
                ctx.users["vendors"],
            )

        ctx.timeline.at(ctx.later(24 * 5, 24 * 20), ctx.users["vendors"], settle)


def _reissue(ctx: DemoContext, story: Story) -> None:
    from sales.services import reissue_line

    rng = ctx.rng
    line = story.invoice_lines[0]
    line.refresh_from_db()
    if line.vendor_cost is None or line.travel_date is None:
        return
    today = ctx.timeline.now.date() if ctx.timeline.now else ctx.start
    reissue_line(
        line,
        {
            "reason": "Date change requested by the passenger",
            "vendor_cost": data.round_to(rng.uniform(2000, 6000), 100),
            "customer_charge": data.round_to(rng.uniform(4000, 8000), 100),
            "new_travel_date": line.travel_date + dt.timedelta(days=rng.randint(3, 10)),
            "reissued_on": today,
        },
        story.seller,
    )
    ctx.counts["reissues"] += 1
    _schedule_payment(ctx, story)
