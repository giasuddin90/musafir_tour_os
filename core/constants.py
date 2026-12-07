"""Shared choices used by several apps (Constitution II: no magic strings)."""

from django.db import models
from django.utils.translation import gettext_lazy as _


class ServiceType(models.TextChoices):
    """Service types of the service list and invoice lines (selects the line-details form)."""

    AIR_TICKET = "AIR_TICKET", _("Air ticket")
    VISA = "VISA", _("Visa")
    TOUR = "TOUR", _("Tour package")
    HOTEL = "HOTEL", _("Hotel")
    HAJJ_UMRAH = "HAJJ_UMRAH", _("Hajj / Umrah")
    MEDICAL = "MEDICAL", _("Medical")
    STUDY = "STUDY", _("Study abroad")
    OTHER = "OTHER", _("Other")


class PaymentMethod(models.TextChoices):
    """How money moves in or out (no online payments in Release 1)."""

    CASH = "CASH", _("Cash")
    BANK_TRANSFER = "BANK_TRANSFER", _("Bank transfer")
    BKASH = "BKASH", _("bKash")
    NAGAD = "NAGAD", _("Nagad")
    CARD = "CARD", _("Card")


class DataLevel(models.TextChoices):
    """How much data a role sees inside a module (FR-002)."""

    OWN = "OWN", _("Own")
    TEAM = "TEAM", _("Team")
    BRANCH = "BRANCH", _("Branch")
    COMPANY = "COMPANY", _("Company")


class Module(models.TextChoices):
    """Modules that carry a data level per role."""

    CRM = "CRM", _("CRM and inbox")
    CUSTOMERS = "CUSTOMERS", _("Customers")
    SALES = "SALES", _("Sales")
    VENDORS = "VENDORS", _("Vendors")
    FINANCE = "FINANCE", _("Accounts")
    SETTINGS = "SETTINGS", _("Settings")
    USERS = "USERS", _("Users")
    AUDIT = "AUDIT", _("Audit")
    OPERATIONS = "OPERATIONS", _("Operations")


class NotificationKind(models.TextChoices):
    """Staff alerts (no automatic customer reminders exist)."""

    FOLLOW_UP_DUE = "FOLLOW_UP_DUE", _("Follow-up due")
    FOLLOW_UP_OVERDUE = "FOLLOW_UP_OVERDUE", _("Follow-up overdue")
    LEAD_ASSIGNED = "LEAD_ASSIGNED", _("Lead assigned")
    LEAD_REASSIGNED = "LEAD_REASSIGNED", _("Lead reassigned")
    UNASSIGNED_LEAD = "UNASSIGNED_LEAD", _("Unassigned lead")
    NEW_MESSAGE = "NEW_MESSAGE", _("New message")
    PASSPORT_EXPIRY = "PASSPORT_EXPIRY", _("Passport expiry")
    INVOICE_OVERDUE = "INVOICE_OVERDUE", _("Invoice overdue")
    REFUND_AWAITING_APPROVAL = "REFUND_AWAITING_APPROVAL", _("Refund awaiting approval")
    VENDOR_DUE = "VENDOR_DUE", _("Vendor payment due")
    VENDOR_COST_MISSING = "VENDOR_COST_MISSING", _("Vendor cost missing")
    MESSAGE_FAILED = "MESSAGE_FAILED", _("Message failed")
    LEAVE_REQUESTED = "LEAVE_REQUESTED", _("Leave requested")
    LEAVE_DECIDED = "LEAVE_DECIDED", _("Leave decided")
    PAYSLIP_READY = "PAYSLIP_READY", _("Payslip ready")
    TASK_ASSIGNED = "TASK_ASSIGNED", _("Task assigned")
    TASK_OVERDUE = "TASK_OVERDUE", _("Task overdue")
    TICKET_TIME_LIMIT = "TICKET_TIME_LIMIT", _("Ticket time limit")
    INVESTOR_STATEMENT = "INVESTOR_STATEMENT", _("Investor statement ready")
    LOAN_INSTALMENT_DUE = "LOAN_INSTALMENT_DUE", _("Loan instalment due")
    DEVICE_OFFLINE = "DEVICE_OFFLINE", _("Attendance device offline")


class DocType(models.TextChoices):
    """Numbered document types and their prefixes."""

    INVOICE = "INVOICE", _("Invoice")
    RECEIPT = "RECEIPT", _("Receipt")
    REFUND_NOTE = "REFUND_NOTE", _("Refund note")
    VENDOR_PAYMENT = "VENDOR_PAYMENT", _("Vendor payment")
    EXPENSE = "EXPENSE", _("Expense")
    SERVICE_CASE = "SERVICE_CASE", _("Service case")


DOC_PREFIX: dict[str, str] = {
    DocType.INVOICE: "INV",
    DocType.RECEIPT: "RCP",
    DocType.REFUND_NOTE: "RFN",
    DocType.VENDOR_PAYMENT: "VPY",
    DocType.EXPENSE: "EXP",
    DocType.SERVICE_CASE: "CASE",
}

PAGE_SIZE = 25
