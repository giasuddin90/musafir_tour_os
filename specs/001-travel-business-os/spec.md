# Feature Specification: Musafir Travel Business Operating System

**Feature Branch**: `001-travel-business-os`

**Created**: 2026-11-23

**Status**: Draft

**Input**: User description: "prd and design/MUSAFIR TOURS-PRD-SRS.pdf" — the Musafir Tours Product Requirements
Document v1.0 (ERP + CRM + AI). Requirement IDs from the PRD (for example `CRM-01`, `AC-03`) are kept in
brackets after each functional requirement so every item can be traced back to the source document.

## Overview

Musafir Tours will run its entire travel business on one connected platform. Sales, customers, operations,
vendors, accounts, investment, HR and AI share a single source of truth instead of spreadsheets, chat threads
and paper files. The platform must let management answer three questions at any moment:

1. Where are our customers and sales opportunities?
2. Where are our bookings, operations and money?
3. What is happening in the business right now, and what should we do next?

Every customer, booking, taka and task is traceable through the business cycle:
**Lead → Customer & Requirement → Price Offer & Follow-up → Invoice & Payment → Documents & Operations →
Vendor & Service Delivery → Support & Feedback → (repeat sale)**.

The platform covers eight service lines, each with its own workflow on top of shared CRM, sales and accounts:

| Service line | Workflow stages | Key vendors |
|---|---|---|
| Air Ticketing | Search → Price offer → Hold/PNR → Issue → Reissue/Refund | Airlines, GDS, consolidators |
| Visa Processing | Inquiry → Checklist → Documents → Verification → Submission → Approved/Rejected → Delivery | Embassies, VFS, visa partners |
| Tour Packages | Enquiry → Itinerary → Price offer → Booking → Pre-departure → Trip → Feedback | Tour operators, transport, guides |
| Hotel Booking | Request → Availability → Price offer → Confirm → Voucher | Hotels, bed banks |
| Hajj & Umrah | Registration → Package → Documents → Visa → Flight & Hotel → Departure → Return | Ministry agents, Saudi partners |
| Medical Tourism | Enquiry → Hospital selection → Appointment → Medical visa → Travel → Follow-up | Hospitals, attendant services |
| Study Abroad | Counselling → University shortlist → Application → Offer → Student visa → Departure | Universities, agents |
| Corporate Travel | Account setup → Travel request → Approval → Booking → Monthly billing | Airlines, hotels |

### User roles

| Role | Primary access |
|---|---|
| Management / Owner | Everything, company-wide dashboards, AI insights |
| Sales Manager | Team leads, invoices, refunds and reissues, targets, reports |
| Sales Executive | Own leads, customers, invoices |
| Operations Officer | Assigned visa, ticket, tour, hotel and Umrah cases |
| Accounts Officer | Payments, refunds, expenses, expense report, profit & loss |
| Vendor Manager | Vendors, vendor ledgers, vendor payments and refunds, dues |
| HR Officer | Employees, attendance, leave, payroll |
| Customer Support | Customer queries, service status, complaints |
| Investor (simple read-only portal) | Own investment and profit statements only |

Permissions follow the rule **Module → Action → Data Level**: a Sales Executive sees only their own leads, a
Sales Manager sees the team's leads, and Management sees the whole company.

## Clarifications

### Session 2026-11-23

- Q: Which user stories make up the first release? → A: P1 only; P2 and P3 follow in later increments. (P1 is
  Stories 1–6 after the 2026-11-24 changes.)
- Q: How are vendor costs paid in USD or SAR recorded? → A: BDT only; staff convert before entering, and no
  foreign amounts or exchange rates are stored.
- Q: Is the optional investor portal in scope? → A: Yes, as a simple feature: a read-only view of the
  investor's own investments, profit distributions and statements; nothing more.
- Q: Which channels create leads automatically in the first release? → A: WhatsApp and Facebook Messenger
  only; all other channels are entered by staff. Channels must be pluggable so website, Instagram, email and
  others can be added later without redesign.
- Q: Do invoices calculate VAT? → A: VAT is a company setting that can be switched on or off; when on, VAT
  at the configured rate is calculated on the invoice and shown as its own line; when off, no VAT appears.
- Q: Is existing data imported at launch? → A: No. The system starts fresh; when a customer or vendor with an
  old due is added, staff enter that due as an opening balance on the record.
- Q: How are leads scored in the first release? → A: Manually; the salesperson sets HOT, WARM or COLD.
  Automatic scoring arrives with the AI release.
- Q: How are customer payments taken in the first release? → A: Manual recording only. Staff record each
  payment received (cash, bank, bKash, Nagad, card) with its reference; there is no online payment link or
  payment gateway.
- Q: How do staff sign in, and what happens when they forget their password? → A: Simple email and password
  sign-in for everyone, with no second factor or one-time code (this replaces the PRD's two-factor item). There
  is no self-service "forgot password"; the super admin resets the password and gives it to the user.
- Q: Which languages does the system use? → A: English only — the interface, documents, message templates,
  reminders and AI replies are all in English (this replaces the PRD's Bangla + English items).
- Q: Must uploaded documents be encrypted and every view of them audited? → A: No — keep it simple. Uploads are
  stored as normal private files (not publicly reachable) and shown only to authorised roles; viewing a
  document is not written to the audit trail.
- Q: Must passport and NID numbers be encrypted in the database? → A: No. They are stored as normal fields,
  protected by role permissions (hidden from roles not allowed to see them) and kept out of logs.

### Session 2026-11-24

- Q: Are quotations needed? → A: No. Staff create invoices directly; price offers are shared by message or call.
- Q: Is a counter (POS) screen needed? → A: No. The single invoice screen covers counter sales ("Save and
  receive payment").
- Q: Is inventory (block seats, allotments, pre-bought packages) needed? → A: No. Musafir is a service
  business; vendor services carry their vendor and vendor cost on the invoice line, which goes to the vendor
  ledger.
- Q: How are customers paid in and paid back? → A: They pay when the invoice is created or later after it is
  sent. Ticket refunds and reissues are handled from the invoice line: refunds track money coming back from
  the vendor and money going back to the customer; reissues add the vendor's extra cost to the vendor ledger
  and the customer's extra charge to the same invoice.
- Q: Is the vendor ledger part of the first release? → A: Yes (new Story 5), because vendor costs are entered on
  every vendor invoice line from day one.
- Q: Are automatic customer reminders (payment due, missing documents, travel date, visa status) needed? → A:
  No. They are removed from scope in every release; staff remind customers themselves. Staff alerts (overdue
  invoices, follow-ups, passport expiry, vendor dues) and birthday/anniversary greetings stay.
- Q: How much accounting does Musafir need? → A: Keep it simple: expense tracking, an expense report and a
  profit & loss statement. There is no chart of accounts, journal or double-entry bookkeeping, and no bank
  reconciliation, balance sheet, cash flow statement, fixed assets, depreciation or period close. Customer and
  vendor balances are worked out directly from invoices, payments, refunds and opening balances.
- Q: When does this simple accounting arrive? → A: In the first release, as new P1 Story 6 ("Track expenses and
  see the profit"). Operations becomes Story 7 (P2); the old double-entry accounts story is removed.
- Q: What happens to the WhatsApp and Messenger chats behind a lead? → A: The whole conversation is synced into
  the system — every message the customer sends and every reply sent from the system, with attachments and
  delivery status — and staff read and reply to it from a **Conversations inbox** in the dashboard (as well as
  from the lead and customer timeline). This is part of the first release (Story 2, FR-019a–FR-019h).

## User Scenarios & Testing *(mandatory)*

Stories are ordered by business priority. P1 stories together form the minimum viable platform (a salesperson
can capture a lead, build a customer profile, invoice services, collect money, handle refunds and reissues, and
see what is owed to each vendor; management can track expenses and see the profit; all under proper access
control).
Each story can be built, tested and demonstrated on its own once the P1 foundation (Story 1) exists.

### User Story 1 - Set up the company and control who sees what (Priority: P1)

The owner configures the company profile, branches, staff accounts and roles. Each staff member signs in and
sees only the modules, actions and records their role and data level allow. Sensitive data (cost price,
profit, salary, investor data, vendor credentials, identity documents) is hidden from roles that do not need
it, and every important action is recorded in an audit trail.

**Why this priority**: Every other module depends on knowing who the user is, which branch they belong to and
what they may see. Holding passports and vendor credentials without access control is not acceptable.

**Independent Test**: Create a company with two branches and users in three roles; sign in as each and confirm
each sees exactly the menus, actions and records allowed; confirm the super admin can reset a user's password;
confirm every change appears in the audit trail.

**Acceptance Scenarios**:

1. **Given** the owner has created a Sales Executive account, **When** that executive signs in, **Then** they see
   only the sales and customer modules and only records assigned to them.
2. **Given** a Sales Manager leads a team of three executives, **When** the manager opens the lead list, **Then**
   they see all leads owned by their team and none owned by other teams.
3. **Given** a staff member has forgotten their password, **When** the super admin sets a new password for that
   user, **Then** the user can sign in with their email and the new password, the old password no longer works,
   and the reset is recorded in the audit trail (without the password itself).
4. **Given** a Sales Executive opens an invoice, **When** the invoice is displayed, **Then** vendor cost and profit
   figures are not shown.
5. **Given** any user edits a customer's phone number, **When** an auditor opens the audit trail, **Then** the
   entry shows who made the change, when, and the old and new values.
6. **Given** the company profile includes logo, branch addresses, trade licence and IATA/ATAB details, **When**
   any invoice or voucher is printed, **Then** those details appear on it.

---

### User Story 2 - Capture every lead and work it to a result (Priority: P1)

Leads from WhatsApp and Facebook Messenger are created automatically; leads from phone calls, walk-in visits
and any other source are entered by staff. Each lead lands in one pipeline (New → Contacted → Requirement Collected → Qualified → Offer Sent →
Follow-up/Negotiation → Won or Lost with reason), is assigned to a salesperson, scored HOT/WARM/COLD, and
followed up on schedule until it is won or lost.

The WhatsApp or Messenger chat behind a lead is not left on someone's phone: the **whole conversation is
synced into the system** — every customer message (text, photos, documents, voice notes) and every reply sent
from the system, with who sent it and whether it was delivered and read. Staff work these chats from a
**Conversations inbox** in the dashboard: they see all their conversations in one list with unread counts,
open one to see the full history next to the lead and customer details, and **reply from the dashboard**; the
reply reaches the customer on the same WhatsApp or Messenger thread. The same conversation also appears on the
lead and customer timeline.

**Why this priority**: Growing sales by never losing a lead is the first business objective in the PRD.

**Independent Test**: Send a WhatsApp message to the business number and enter one walk-in lead manually;
confirm both appear in the pipeline with source tags, are assigned by the configured rule, can be moved through every
stage on the board, and cannot be marked Lost without a reason; confirm an overdue follow-up raises an alert.
Then open the Conversations inbox, confirm the WhatsApp chat is there unread with the original message, reply
from the dashboard, confirm the reply arrives on the customer's WhatsApp and shows as delivered and read, send a
photo back from the customer's phone and confirm it appears in the same conversation; repeat with Messenger.

**Acceptance Scenarios**:

1. **Given** a new contact sends a message to the business WhatsApp or Facebook Messenger account, **When** the
   message is received, **Then** a new lead is created with source "WhatsApp" or "Messenger", the message
   text, and an assigned owner.
2. **Given** round-robin assignment is configured for the Visa service, **When** three visa leads arrive,
   **Then** they are assigned to three different eligible salespeople in rotation.
3. **Given** a lead is assigned and the owner has not responded within the configured time, **When** the time
   passes, **Then** the lead is reassigned according to the rule and both people are notified.
4. **Given** a salesperson drags a lead to "Lost", **When** no loss reason is selected, **Then** the move is
   refused until a reason is given.
5. **Given** a new lead's phone number matches an existing customer, **When** the lead is created, **Then** it is
   linked to that customer record instead of creating a duplicate customer.
6. **Given** a follow-up is scheduled for 3 pm today, **When** 3 pm passes without the follow-up being completed,
   **Then** it shows as overdue on the salesperson's list and they receive an alert.
7. **Given** a salesperson judges a lead to be urgent, **When** they set its score to HOT, **Then** the score
   is visible on the board and list views and leads can be filtered by score.
8. **Given** a lead was created from a WhatsApp message, **When** the customer sends three more messages and a
   passport photo, **Then** all of them appear, in order, in that lead's conversation in the Conversations inbox
   and on the lead timeline within 1 minute, without refreshing the page, and the conversation shows as unread
   for its owner.
9. **Given** a salesperson opens an unread WhatsApp conversation in the inbox, **When** they type a reply and
   send it, **Then** the customer receives it on the same WhatsApp chat, the reply is saved in the conversation
   with the salesperson's name and time, and its status moves from Sent to Delivered to Read as the customer's
   phone reports it.
10. **Given** a customer's last message on WhatsApp was more than 24 hours ago, **When** staff open the
    conversation, **Then** the reply box says the free-reply window has closed and offers only approved
    WhatsApp templates; once the customer replies, free text is allowed again.
11. **Given** a Sales Executive is signed in, **When** they open the Conversations inbox, **Then** they see only
    conversations of the leads and customers they own (managers see their team's, Management sees all), and can
    filter by channel, unread, assigned to me and lead stage, and search by name, phone or message text.
12. **Given** a lead is reassigned to another salesperson, **When** the new owner opens the inbox, **Then** the
    conversation with its full history is in their list and the previous owner no longer sees it (unless their
    data level covers it).
13. **Given** a customer sends a PDF bank statement in the chat, **When** staff choose "Save to documents" on it,
    **Then** the file is stored in that customer's document vault with a document type, linked back to the
    message.

---

### User Story 3 - See a customer's full picture in seconds (Priority: P1)

Any authorised employee opens a single customer profile (individual, family group or corporate) and sees
contact and identity details, family members, every booking across all service lines, payment history and
outstanding balance, the document vault, and a single timeline of every message, call, note and follow-up.

**Why this priority**: A 360° profile is what lets any employee serve any customer and is the base for repeat
sales; sales, operations and accounts all hang off the customer record.

**Independent Test**: Create a family customer with two travellers, upload passports, add a booking, a payment
and a WhatsApp conversation; open the profile and confirm all of it appears in one view with correct balance,
and that a passport nearing expiry raises an alert.

**Acceptance Scenarios**:

1. **Given** a customer has a visa booking, an air ticket and an Umrah booking, **When** staff open the profile,
   **Then** all three bookings appear in the service history with their current status.
2. **Given** a customer has paid ৳30,000 of a ৳50,000 invoice, **When** staff open the profile, **Then** the
   outstanding balance shows ৳20,000.
3. **Given** a passport in the vault expires within the configured warning window (default 6 months), **When**
   the daily check runs, **Then** the customer's owner receives an expiry alert.
4. **Given** a customer has exchanged WhatsApp messages, emails and calls, **When** staff open the timeline,
   **Then** all interactions appear in date order with channel and author.
5. **Given** a Customer Support user opens a profile, **When** the document vault is shown, **Then** identity
   documents are visible only if the role is authorised to view them.

---

### User Story 4 - Sell services on one simple invoice, including refunds and reissues (Priority: P1)

Musafir sells services, not stock, so there are no quotations, no counter (POS) screen and no inventory.
Staff create **one invoice per customer booking** and add a line for each service sold (air ticket, visa,
hotel, tour package, Hajj/Umrah, medical, study abroad, or any other service). Each line holds the service
details (for example PNR, ticket number and route for a ticket), the traveller, and the selling price.

- **Direct services** (Musafir's own work, such as a visa processing fee or consultancy) have no vendor: the
  whole line is Musafir's income.
- **Vendor services** (an air ticket bought from a consolidator, a hotel, an Umrah package from a Saudi agent)
  also carry the **vendor and the vendor cost** on the same line. Saving the line adds that cost to the
  vendor's ledger as money Musafir owes, and shows the profit on the line to authorised roles.

The customer can pay **straight away** (staff record the payment on the same screen while creating the
invoice) or **later**, after the invoice is sent to them by WhatsApp or email. Each invoice shows a clear
status (Draft, Unpaid, Partially Paid, Paid, Overdue, Cancelled, Refunded).

After the sale, two things often happen to a service, and both are handled **from the invoice line** without
creating a new document:

- **Refund**: the ticket (or other service) is cancelled. Staff enter what the vendor will return (vendor
  cost minus the vendor's penalty) and what the customer gets back (what they paid minus the refund
  charges). The vendor refund is added to the vendor ledger and tracked until the money is received or
  adjusted against the vendor balance. The customer refund is paid out or kept as customer credit.
- **Reissue**: the ticket date or route changes. Staff enter the vendor's reissue cost (fare difference and
  penalty), which is added to the vendor ledger, and the customer's reissue charge (fare difference,
  penalty and Musafir's service charge), which is added to the same invoice and increases what the customer
  owes. The old and new ticket details are both kept.

**Why this priority**: This is where revenue, vendor dues and profit are created; without it the platform
cannot replace current invoicing.

**Independent Test**: Create an invoice with one vendor ticket line (vendor cost ৳72,000, price ৳80,000) and
one direct visa-fee line (৳3,000); record ৳50,000 cash on the same screen; send the invoice; record the
balance later by bKash; reissue the ticket with a vendor cost of ৳5,000 and customer charge of ৳6,500; then
refund it. Confirm the invoice status, customer balance, vendor ledger and line profit are correct after
every step.

**Acceptance Scenarios**:

1. **Given** a customer has booked a ticket and a visa, **When** staff create one invoice with a vendor ticket
   line (vendor: ABC Consolidator, cost ৳72,000, price ৳80,000) and a direct visa-fee line (৳3,000), **Then**
   the invoice total is ৳83,000, ABC Consolidator's ledger shows ৳72,000 owed for that ticket, and authorised
   roles see line profit ৳8,000 and ৳3,000.
2. **Given** a customer pays at the counter, **When** staff choose "Save and receive payment" and record
   ৳83,000 in cash, **Then** the invoice is confirmed, status shows Paid, and a receipt is issued — in one step.
3. **Given** a customer will pay later, **When** staff choose "Save and send", **Then** the invoice is confirmed
   with status Unpaid and sent to the customer by WhatsApp or email.
4. **Given** an Unpaid invoice of ৳83,000, **When** staff record ৳20,000 by bKash with the transaction ID,
   **Then** status changes to Partially Paid, the balance shows ৳63,000, and a receipt is issued.
5. **Given** an invoice with a due date of yesterday and a balance above zero, **When** anyone opens it or the
   invoice list, **Then** it shows Overdue and the owner is notified (no reminder is sent to the customer).
6. **Given** a Paid invoice with a ticket line, **When** staff record a reissue with vendor reissue cost ৳5,000
   and customer charge ৳6,500 and the new travel date, **Then** the vendor ledger shows ৳5,000 more owed, the
   invoice total rises by ৳6,500, status returns to Partially Paid, and the line shows both the old and the new
   ticket details.
7. **Given** a customer fully paid a ৳80,000 ticket (vendor cost ৳72,000), **When** an authorised user approves
   a refund where the vendor returns ৳65,000 (penalty ৳7,000) and Musafir keeps a ৳10,000 refund charge,
   **Then** the customer is owed ৳70,000 (paid out or kept as credit), the vendor ledger shows ৳65,000 refund
   due from the vendor, the line status shows Refunded, and the line profit shows ৳3,000 (৳10,000 charge −
   ৳7,000 vendor penalty).
8. **Given** a vendor refund of ৳65,000 is pending, **When** the vendor pays it by bank (or the vendor manager
   adjusts it against what Musafir owes that vendor), **Then** the vendor refund shows as received and the
   vendor balance updates.
9. **Given** VAT is switched on at 15% in company settings, **When** a ৳10,000 invoice is confirmed, **Then**
   the invoice shows a separate VAT line of ৳1,500; **and given** VAT is switched off, the same invoice shows no
   VAT line.
10. **Given** an invoice has a visa line and a ticket line, **When** it is printed or shared, **Then** one clear
    layout with the company's branding shows each line with the details that matter for its service (PNR and
    route for the ticket, country and visa type for the visa) and never shows vendor cost or profit.

---

### User Story 5 - Know what we owe every vendor (Priority: P1)

The vendor manager keeps a directory of vendors by type. Every vendor cost, reissue cost and vendor refund
from sales lands automatically in that vendor's ledger. The vendor manager records payments made to vendors
(cash, bank transfer, bKash, Nagad, card) and vendor refunds received, enters opening balances for vendors
with old dues, and sees at a glance how much is owed to each vendor and what is due soon.

**Why this priority**: Vendor services are most of Musafir's sales; if vendor dues are not tracked from day
one, profit and payables are wrong from the start.

**Independent Test**: Add a consolidator with an opening balance of ৳100,000 owed; sell two tickets from it on
invoices (costs ৳72,000 and ৳40,000); pay the vendor ৳150,000; refund one ticket with ৳35,000 coming back from
the vendor. Confirm the vendor ledger lists each entry linked to its invoice or payment and the balance is
৳27,000 owed.

**Acceptance Scenarios**:

1. **Given** a vendor line is saved on an invoice, **When** the vendor manager opens that vendor's ledger,
   **Then** the cost appears with the invoice number, customer, service and date, linked to the invoice.
2. **Given** Musafir owes a vendor ৳212,000, **When** the vendor manager records a ৳150,000 bank payment with its
   reference, **Then** the balance owed becomes ৳62,000 and the payment appears in the ledger.
3. **Given** a vendor with an old due of ৳100,000 is added, **When** the opening balance is entered with its
   as-of date, **Then** it is the first line of the vendor ledger and counts in the balance owed.
4. **Given** vendor costs have due dates, **When** a vendor payment is due within 3 days, **Then** the vendor
   manager and accounts are alerted, and the vendor dues list shows it at the top.
5. **Given** an invoice with vendor lines is cancelled before the service was bought, **When** the cancellation
   is confirmed, **Then** the vendor costs are reversed in the vendor ledger (or replaced by the vendor's
   cancellation charge if one is entered).

---

### User Story 6 - Track expenses and see the profit (Priority: P1)

Accounting is kept deliberately simple: there is no chart of accounts, no journal and no double-entry
bookkeeping. Accounts staff record each office and operating expense in under a minute (date, category,
amount, where it was paid from, and an optional receipt photo), on a phone or a desktop. From that and the
sales already in the system, management gets two things: an **expense report** showing where the money went
(by category, branch and month) and a **profit & loss statement** (sales − vendor costs − expenses) for any
period. Both are worked out directly from invoices, reissues, refunds, cancellations and expenses, so there
is nothing to post, balance or close.

**Why this priority**: The owner needs to know from day one whether the business makes money and where it
spends. Sales and vendor costs (Stories 4–5) already hold most of the numbers; expenses are the only missing
piece, and they are small to add.

**Independent Test**: In one month, confirm the Story 4 worked example (air ticket ৳80,000 with vendor cost
৳72,000, visa fee ৳3,000, then a reissue with customer charge ৳6,500 and vendor cost ৳5,000) and record two
expenses (office rent ৳6,000 paid from the bank, internet ৳1,500 paid in cash). Open the month's profit & loss:
sales ৳89,500, vendor costs ৳77,000, gross profit ৳12,500, expenses ৳7,500, net profit ৳5,000. Open the month's
expense report: total ৳7,500, Office rent ৳6,000 (80%) and Internet & phone ৳1,500 (20%).

**Acceptance Scenarios**:

1. **Given** an accounts officer on a phone, **When** they record an expense of ৳6,000 under "Office rent", paid
   from the bank account, with a photo of the receipt, **Then** it is saved with a number (`EXP-…`), appears in
   the expense list and in the month's expense report under Office rent, and the receipt can be opened from it.
2. **Given** the independent-test data, **When** management opens the month's profit & loss, **Then** it shows
   sales and vendor costs by service type, gross profit ৳12,500, expenses by category ৳7,500 and net profit
   ৳5,000, with the previous month alongside; VAT collected is shown as a note and is not counted as sales.
3. **Given** a ticket sold for ৳80,000 with vendor cost ৳72,000 is refunded in the same month (vendor returns
   ৳65,000, refund charge ৳10,000), **When** the profit & loss for that month is opened, **Then** that ticket adds
   sales ৳10,000, vendor costs ৳7,000 and gross profit ৳3,000.
4. **Given** a courier cost of ৳500 is recorded as an expense linked to a visa line on an invoice, **When** an
   authorised user opens that invoice, **Then** the line's profit is ৳500 lower, and the profit & loss counts the
   ৳500 once, under expenses.
5. **Given** two lines in the period still show "vendor cost missing", **When** the profit & loss is opened,
   **Then** a warning says profit is overstated until 2 vendor costs are entered, with a link to those lines.
6. **Given** the profit & loss is on screen, **When** the user clicks any figure (for example "Vendor costs –
   Air ticket"), **Then** the invoice lines, reissues, refunds or expenses behind it are listed and add up to
   that figure.
7. **Given** the expense report for a month filtered to one branch, **When** it runs, **Then** it shows the total
   per category with its share and the change against the previous month, a month-by-month total for the last
   12 months, and every expense in the period; it can be printed or downloaded as a CSV spreadsheet showing the
   filters used.
8. **Given** an expense was entered wrongly, **When** accounts edits or deletes it, **Then** the reports change
   at once, the audit trail shows the old and new values, and a deleted expense can be restored.
9. **Given** a Sales Executive is signed in, **When** they look for the profit & loss or the expense report,
   **Then** neither is in their menu and their links return "not found".

---

### User Story 7 - Run every service case to completion (Priority: P2)

Every confirmed booking creates an operations case that follows the stages of its service line. The
country- and service-specific document checklist loads automatically, the case cannot advance while mandatory
documents are missing, tasks with deadlines are assigned to staff, and one travel calendar shows departures,
visa appointments and ticket time limits. Embassy and partner emails arriving in the dedicated visa mailbox
are linked to the right visa case.

**Why this priority**: Operations is where customer promises are kept; missed deadlines cost money and
reputation. It needs sales (P1) in place to create cases.

**Independent Test**: Confirm a Schengen tourist visa booking; confirm a case is created with the Schengen
checklist, that it cannot move from Documents to Submission while the bank statement is missing, that a
task with a due date appears in the officer's "my tasks", and that the appointment appears on the calendar.

**Acceptance Scenarios**:

1. **Given** an invoice for a Schengen tourist visa is confirmed, **When** the booking is saved, **Then** a visa
   case is created at stage "Inquiry" with the Schengen tourist visa checklist attached.
2. **Given** a case has a mandatory document missing, **When** the officer tries to move it past the documents
   stage, **Then** the move is refused and the missing items are listed.
3. **Given** a task is due today and not done, **When** the due time passes, **Then** it is escalated to the
   officer's manager.
4. **Given** an air ticket on hold has a ticketing time limit tomorrow, **When** staff open the travel calendar,
   **Then** the time limit is shown alongside upcoming departures and visa appointments.
5. **Given** an embassy emails the visa mailbox quoting the applicant's reference, **When** the email arrives,
   **Then** it is logged on the matching visa case timeline.
6. **Given** a corporate customer's employee submits a travel request, **When** the request is approved,
   **Then** a booking can be made against it and it is included in that corporate account's monthly bill.

---

### User Story 8 - See the business in real time (Priority: P3)

Management opens a dashboard showing today's leads, sales, follow-ups, bookings, upcoming trips, pending
visas, receivables, payables, revenue, expenses and gross profit, and runs any standard report filtered by
date, branch, service and employee, exporting it to Excel or PDF.

**Why this priority**: Dashboards turn the data captured by P1/P2 stories into decisions; they add value only
once those modules hold data.

**Independent Test**: With sample data in sales, vendors and accounts, open the dashboard and each report,
apply date, branch, service and employee filters, and export to Excel and PDF; confirm totals match the
underlying records.

**Acceptance Scenarios**:

1. **Given** five leads were created today, **When** management opens the dashboard, **Then** "Today's leads"
   shows 5.
2. **Given** the lead loss report is filtered by salesperson, **When** it runs, **Then** lost leads are grouped
   by reason and source for that salesperson only.
3. **Given** any report is on screen, **When** the user exports it, **Then** an Excel file and a PDF file with the
   same figures and filters are produced.
4. **Given** a Sales Manager opens the employee performance report, **When** it runs, **Then** it shows only
   their team's leads, conversions, sales and target achievement.
5. **Given** several vendors supply the same route, **When** a manager opens the vendor performance report,
   **Then** cost, refund and reissue charges and logged service issues are compared side by side.

---

### User Story 9 - Manage staff, attendance, leave and payroll (Priority: P3)

HR keeps employee records, records attendance from manual entry, mobile check-in or biometric devices, manages
leave requests and balances, and runs payroll that includes deductions, advances and sales commission
calculated from each employee's actual sales.

**Why this priority**: Linking incentives to real sales builds accountability, but the business can operate
before HR moves onto the platform.

**Independent Test**: Create two employees, record a month of attendance including late arrivals, approve one
leave request, record sales for one employee, run payroll and confirm payslips include late deductions, the
leave, the advance and the commission.

**Acceptance Scenarios**:

1. **Given** an employee checks in after the configured start time, **When** attendance is recorded, **Then** the
   day is marked late.
2. **Given** an employee requests 2 days of annual leave with 5 days remaining, **When** the manager approves,
   **Then** the balance becomes 3 days.
3. **Given** a Sales Executive closed ৳500,000 of sales under a 1% commission rule, **When** payroll runs for the
   month, **Then** the payslip includes ৳5,000 commission.
4. **Given** a user without HR or Management role, **When** they look for salary information, **Then** it is not
   visible to them anywhere in the system.

---

### User Story 10 - Track investments, investor profit and loans (Priority: P3)

Management records investors and their capital and profit-share terms, calculates each investor's share of
period profit, and tracks loans taken and given with their schedules, instalments and outstanding balances.

**Why this priority**: Important for financial control and investor trust, but used by few people and at
period end only.

**Independent Test**: Record two investors with 60/40 profit share, close a period with known profit, run the
distribution and confirm each investor's amount; record a loan with a monthly schedule, pay one instalment and
confirm the outstanding balance and next due alert.

**Acceptance Scenarios**:

1. **Given** investors A and B with 60% and 40% shares and a period profit of ৳1,000,000, **When** the
   distribution is calculated, **Then** A is allocated ৳600,000 and B ৳400,000.
2. **Given** a loan with a monthly instalment, **When** the instalment due date approaches, **Then** an alert is
   raised to accounts.
3. **Given** an instalment is paid, **When** it is recorded, **Then** the outstanding balance is reduced and the
   payment is posted to accounts.
4. **Given** an investor has been given a sign-in, **When** they sign in, **Then** they see a simple read-only
   view of only their own investments, profit distributions and statements, and nothing else in the system.

---

### User Story 11 - AI answers customers around the clock (Priority: P3)

An AI agent replies to customer messages on WhatsApp, Messenger and the website in English using
the company knowledge base, extracts the customer's requirement (destination, service, travel date,
travellers, budget, intent) into a new or existing lead, and hands complex or sensitive conversations to the
right employee with full context.

**Why this priority**: Large impact on response time, but it depends on the CRM (P1) and a populated
knowledge base, and must be introduced carefully.

**Independent Test**: Load knowledge-base entries for one visa type; send a WhatsApp message asking
about that visa; confirm the reply matches the knowledge base, a lead is created with extracted details, and
a complaint message is handed to a human with the conversation attached.

**Acceptance Scenarios**:

1. **Given** the knowledge base holds the Thailand tourist visa fees and documents, **When** a customer asks on
   WhatsApp at 2 am, **Then** the AI replies in English with the correct information.
2. **Given** a customer writes "2 adults to Dubai on 15 March, budget 1.5 lakh", **When** the AI processes the
   conversation, **Then** a lead is created or updated with destination, travellers, date and budget filled in.
3. **Given** a customer raises a complaint or a question the knowledge base cannot answer, **When** the AI
   detects it, **Then** the conversation is handed to the right employee with the full history and the
   customer is told a person will reply.
4. **Given** a customer has not consented to messaging, **When** the AI or any automation would send an
   unsolicited message, **Then** no message is sent.

---

### User Story 12 - AI advises management and salespeople (Priority: P3)

Management asks business questions in English (for example "What are total sales this month?" or "Which
customer's payment is overdue?") and gets answers from live data. The AI raises proactive alerts (falling
conversion, rising refunds, overdue receivables, low-margin services, pending vendor refunds) and suggests next-best
actions (follow-ups, upsell such as travel insurance with a visa, priority leads) to each salesperson.

**Why this priority**: Highest-leverage insight, but only meaningful once the other modules hold reliable data.

**Independent Test**: With sample data, ask "What are total sales this month?" and confirm the answer equals the sales
report; create a pattern of rising refunds and confirm an alert is raised; confirm a salesperson sees a
suggested follow-up for a HOT lead with no recent contact.

**Acceptance Scenarios**:

1. **Given** this month's sales total ৳2,500,000 in the sales report, **When** Management asks "What are
   total sales this month?", **Then** the AI answers ৳2,500,000 and states the period it used.
2. **Given** a Sales Executive asks the assistant about company-wide profit, **When** the question is answered,
   **Then** the answer respects the executive's data level and does not reveal hidden figures.
3. **Given** refunds this month are notably higher than the previous three-month average, **When** the insight
   check runs, **Then** management receives a "rising refunds" alert with the supporting figures.
4. **Given** a salesperson has a visa lead without travel insurance, **When** they open their next-best-action
   list, **Then** an insurance upsell suggestion appears for that lead.

---

### Edge Cases

- **Duplicate identities**: a lead arrives with a phone number belonging to one customer and a passport number
  belonging to another — the system flags a possible duplicate for staff to resolve and never merges
  automatically when identifiers conflict.
- **Existing customer messages again**: a WhatsApp message from a known customer's number links to that
  customer and opens a new lead only if no open lead exists for the same service.
- **One chat, many leads**: a customer has one ongoing conversation per channel; messages keep flowing into it
  after a lead is won or lost, and a new lead opened from the same chat shares that conversation instead of
  starting an empty one.
- **Same person on WhatsApp and Messenger**: the two conversations stay separate (one per channel) but both
  appear on the same customer timeline once the customer is matched or linked by staff.
- **Message arrives twice**: if the channel delivers the same message more than once, it is stored only once.
- **Messages arrive out of order**: the conversation is always shown in the time the customer sent each
  message, not the time it was received.
- **Reply fails to deliver**: the reply stays in the conversation marked "Failed" with the reason, the sender is
  alerted, and they can retry it; it is never silently dropped.
- **Reply window closed**: outside the channel's free-reply window (24 hours after the customer's last message),
  WhatsApp replies can only use approved templates; on Messenger the reply box explains the window is closed
  and suggests calling or sending a WhatsApp template instead.
- **Unsupported message type**: stickers, reactions, locations or message types the system cannot show are
  stored with a short label (for example "Location shared") so the history is still complete.
- **Message typed on the phone instead of the dashboard**: replies must be sent from the dashboard to be
  recorded; anything sent outside it may not appear in the conversation (see Assumptions).
- **Customer deletes or edits a message**: the system keeps what it received and marks it "Deleted by
  customer" or "Edited" when the channel reports it.
- **Two staff reply at once**: both replies are sent and saved with their author; the inbox shows when another
  user is already viewing or typing in the same conversation to avoid this.
- **Same payment recorded twice**: when a payment is entered with a transaction reference already recorded for
  the same method, the system warns of a possible duplicate before saving.
- **Overpayment**: any amount above the invoice balance is kept as customer credit and shown on the ledger.
- **Confirmed invoice needs to change**: confirmed invoices are never deleted or silently edited; changes go
  through reissue, refund or cancellation, each recorded with date, user and reason, so the ledgers stay
  complete. Drafts can be edited or deleted freely.
- **Refund mismatch**: when the vendor refunds less than the amount refunded to the customer, the difference is
  recorded as a loss against that invoice line.
- **Reissue after full payment**: the invoice returns to Partially Paid with only the reissue charge due.
- **Refund before full payment**: the customer refund is based only on what they paid for that line; if the
  refund charge is more than they paid, the customer still owes the difference and the invoice stays open
  for it.
- **Customer refunded before the vendor pays back**: allowed; the vendor refund stays pending on the vendor
  ledger and in the vendor dues list until it is received.
- **Vendor keeps the refund as credit**: the vendor refund is marked as adjusted against the vendor balance
  instead of money received.
- **Several reissues, then a refund**: each change is recorded in order; the refund uses the line's latest total
  (original price plus all reissue charges).
- **Vendor cost not known at sale time**: the line can be confirmed without it and shows "vendor cost missing"
  until entered; entering it later adds it to the vendor ledger, and every change is audited.
- **Direct service refunded**: only the customer side is refunded; nothing touches a vendor ledger.
- **Customer credit**: money kept as customer credit (overpayment or refund) can be used as payment on any later
  invoice of that customer.
- **Correcting a past month**: there is no period close. The profit & loss is always worked out from current
  records, so fixing a record of an earlier month (for example entering a missing vendor cost or editing an
  expense) changes that month's figures; every such change is in the audit trail. Management can print or
  download the statement at month end to keep a copy.
- **Refund or reissue in a later month**: it is counted in the month it happens, so the month of the original
  sale does not change.
- **Cancelled invoice**: not counted as sales; only a vendor cancellation charge counts, as a vendor cost on the
  cancellation date.
- **Loss-making month**: the profit & loss shows a negative result labelled "Net loss".
- **Same expense entered twice**: an expense with the same date, amount, category and payee as an existing one
  shows a possible-duplicate warning before saving.
- **Salaries before payroll exists**: until payroll (Story 9) is delivered, salaries are recorded as expenses
  under "Salaries & wages"; afterwards each approved payroll run creates those expenses automatically.
- **Ticketing time limit passes**: a held booking whose time limit passes without issue is flagged expired.
- **Passport expiring before travel**: a booking whose travel date is within the warning window of passport
  expiry is flagged before the case can be submitted.
- **Visa rejected**: a rejected case closes with a rejection reason and triggers the refund policy for that
  service.
- **Forgotten password**: the user cannot reset it themselves; they ask the super admin, who sets a new
  password. If the super admin's own password is lost, it is reset from the server by the system operator.
- **Employee leaves the company**: their open leads, cases and tasks must be reassigned before the account is
  deactivated; history keeps the original owner.
- **AI uncertain or sensitive topic**: when the knowledge base has no answer, or the topic is payment,
  complaint, medical or legal, the AI hands over instead of guessing.
- **Customer withdraws consent**: all automated SMS, WhatsApp and email greetings stop immediately for that
  customer; transactional receipts they request are still allowed.
- **Biometric device offline**: attendance captured while a device is offline is accepted when it reconnects
  and is placed on the correct days.
- **Loss-making period**: when a period's profit is zero or negative, investor distribution shows nothing to
  distribute rather than negative payouts, unless the agreement states loss sharing.
- **Messaging channel unavailable**: if WhatsApp, SMS or email delivery fails, the failure is logged on the
  timeline and the message is retried or sent by an alternative channel per configuration.

## Requirements *(mandatory)*

### Functional Requirements

#### Access, security and audit (cross-cutting)

- **FR-001**: System MUST support the roles Management/Owner, Sales Manager, Sales Executive, Operations Officer,
  Accounts Officer, Vendor Manager, HR Officer, Customer Support and Investor, and allow the owner to create
  additional roles.
- **FR-002**: System MUST grant permissions as Module → Action (view, create, edit, delete, approve, export) →
  Data Level (own, team, branch, company), and MUST apply the data level to every list, search, report,
  export and AI answer.
- **FR-003**: System MUST hide cost price, profit, investor data, salary data, vendor credentials and identity
  documents from roles not authorised to see them.
- **FR-004**: Staff MUST sign in with email and password only (no second factor). There MUST be no
  self-service password reset; only the super admin can set a new password for a user. Signed-in users MUST
  be able to change their own password by entering the current one. Repeated failed sign-ins MUST be slowed
  down (temporary lock after 10 failures in 15 minutes).
- **FR-005**: System MUST record every create, edit, delete, approval and sign-in in an audit trail with user,
  time, record, and old and new values; audit entries MUST NOT be editable or deletable by any user.
- **FR-006**: System MUST store vendor credentials encrypted (P2). Passport/NID numbers and uploaded documents
  are not encrypted: numbers are normal fields and documents are normal files in private storage that is never
  publicly reachable. Both are shown only to roles authorised to view identity data, and viewing them is not
  audited.
- **FR-007**: System MUST soft-delete business records (leads, customers, bookings, invoices, payments,
  vendors, employees) so they can be restored, and MUST never remove issued invoices or posted payments.
- **FR-008**: System MUST record customer consent for marketing and greeting messages and MUST NOT send
  automated messages to customers without it.

#### Company settings (CS)

- **FR-009**: Owners MUST be able to maintain the company profile and branches — logo, addresses, trade licence,
  IATA/ATAB details — which appear on invoices, receipts and vouchers. [CS-06]
- **FR-010**: Authorised users MUST be able to connect dedicated visa mailboxes so that incoming embassy and
  partner emails are logged and linked to the matching visa case; unmatched emails go to a review queue.
  [CS-01]
- **FR-011**: System MUST store airline, GDS, consolidator, VFS, embassy-portal and visa-partner credentials,
  visible only to authorised roles, with an access history. [CS-02, CS-03]
- **FR-012**: Authorised users MUST be able to maintain country- and service-specific document checklists (for
  example Schengen tourist visa, Umrah, student visa) with each item marked mandatory or optional. [CS-04]
- **FR-013**: Authorised users MUST be able to maintain a knowledge base of visa rules, package details, FAQs,
  policies and fees, which is the only source the AI agent uses to answer customers. [CS-05]
- **FR-014**: Authorised users MUST be able to maintain invoice, receipt, refund note, voucher, SMS, WhatsApp
  and email templates in English. [CS-07]
- **FR-014a**: Owners MUST be able to switch VAT on or off in company settings and set the VAT rate; a change
  applies only to invoices issued after it, never to invoices already issued.

#### CRM and lead management (CRM)

- **FR-015**: System MUST create leads automatically from WhatsApp and Facebook Messenger in the first
  release, and allow fast manual entry for every other source (phone calls, walk-in visits, website, Instagram,
  email, referrals); every lead MUST carry its source channel and any referral or campaign tag. [CRM-01]
- **FR-015a**: Lead channels MUST be pluggable: adding a new automatic channel later (for example website forms,
  Instagram or email) MUST NOT require changes to the lead pipeline, assignment, scoring or timeline.
- **FR-016**: System MUST show leads in a board (Kanban) view and a list view across the stages New, Contacted,
  Requirement Collected, Qualified, Offer Sent (price shared by message or call; set by hand),
  Follow-up/Negotiation, Won (set automatically when an invoice for the lead is confirmed) and Lost. [CRM-02]
- **FR-017**: System MUST require a loss reason from a configurable list before a lead can be marked Lost.
  [CRM-02]
- **FR-018**: System MUST match new leads and customers against existing records by phone number, email and
  passport number, link exact matches, and flag conflicting matches for staff to resolve. [CRM-03]
- **FR-019**: System MUST show all WhatsApp, Messenger, SMS, email and call notes for a lead or customer on one
  timeline, and allow staff to reply on the original channel from that timeline. [CRM-04]
- **FR-019a**: **Conversation sync** — for WhatsApp and Facebook Messenger the system MUST store the full
  conversation with each contact: every incoming message (text, images, documents, voice notes, video, and a
  label for any type it cannot show) and every reply sent from the system, each with channel, direction,
  sender (customer or staff user), time sent, and delivery status. Incoming messages MUST be stored within 1
  minute of arrival, each message only once, in the order the customer sent them. The conversation MUST be
  linked to its lead(s) and customer and kept for as long as the customer record.
- **FR-019b**: **Conversations inbox** — the dashboard MUST have a Conversations inbox listing conversations
  with contact name and number, channel, last message, time, unread count, owner and linked lead stage,
  newest activity first. Users MUST be able to filter by channel, unread, assigned to me, unassigned and lead
  stage, and search by name, phone number or message text. New messages MUST appear in the inbox and in an
  open conversation without the user refreshing the page.
- **FR-019c**: **Reply from the dashboard** — opening a conversation MUST show its full history beside the
  lead and customer summary (stage, score, owner, balance), and let the user reply with text, an image or a
  file (for example a PDF invoice or receipt), or an approved message template. The reply MUST be sent on the
  same WhatsApp or Messenger thread, saved with the sending user and time, and show its status (Sent,
  Delivered, Read, Failed). A failed reply MUST show the reason and offer a retry.
- **FR-019d**: **Reply window** — the system MUST show when each conversation's free-reply window (24 hours
  after the customer's last message, as set by the channel) closes. Outside it, WhatsApp replies MUST be limited
  to approved templates; Messenger replies MUST follow that channel's rules, and the reply box MUST explain
  when free text cannot be sent.
- **FR-019e**: **Ownership and visibility** — a conversation is owned by the owner of its open lead (or the
  customer's owner when no lead is open) and moves with the lead when it is reassigned. Conversation visibility
  MUST follow the data-level rule (FR-002): own, team, branch or company. Conversations from unknown contacts
  that are not yet assigned MUST be visible to users with the "unassigned conversations" permission (by
  default Sales Managers and Customer Support) so someone can pick them up.
- **FR-019f**: **Notifications and read state** — the owner MUST be notified of a new incoming message; read
  state MUST be tracked per user, so a conversation is unread for a user until they open it; the inbox MUST
  show the total unread count in the main menu.
- **FR-019g**: **Attachments** — images and files received in a conversation MUST be viewable in the system and
  stored as private files (FR-006); an authorised user MUST be able to save any of them into the customer's
  document vault with a document type in one step.
- **FR-019h**: **Internal notes and history integrity** — users MUST be able to add internal notes inside a
  conversation that are never sent to the customer and are clearly marked as internal. Stored messages MUST NOT
  be editable or deletable by staff; if the customer deletes or edits a message and the channel reports it, the
  message is marked accordingly but the received copy is kept.
- **FR-020**: In the first release, salespeople MUST be able to set each lead's score to HOT, WARM or COLD by
  hand, with the score shown on board and list views and usable as a filter. Automatic scoring from travel
  date, budget, responsiveness and AI intent analysis is delivered with the AI stories (Stories 11–12), and the
  salesperson MUST still be able to override it. [CRM-05]
- **FR-021**: System MUST support manual, round-robin and rule-based lead assignment (by service or branch),
  and MUST reassign a lead automatically when the owner does not respond within the configured
  time. [CRM-06]
- **FR-022**: Salespeople MUST be able to schedule follow-ups; the system MUST send reminders before they are due
  and overdue alerts after. [CRM-07]
- **FR-023**: System MUST show the customer's ledger balance and allow document upload directly from the lead
  and customer record. [CRM-08]

#### Customer management (CU)

- **FR-024**: System MUST hold individual, family-group and corporate customers with contact, passport and NID
  details; a family group or corporate customer MUST be able to have multiple travellers. [CU-01]
- **FR-025**: System MUST show every ticket, visa, tour, hotel, Hajj/Umrah, medical and study booking a customer
  has made, with current status. [CU-02, CU-07]
- **FR-026**: System MUST show each customer's receipts, dues and credit balance in one ledger. [CU-03]
- **FR-026a**: Authorised users MUST be able to enter an opening balance (amount owed by or to the customer, with
  an as-of date and note) when adding a customer who has an old due; it appears as the first line of the
  customer ledger and can be collected like any invoice due.
- **FR-027**: System MUST store passports, photos, bank statements, NIDs and visas in a secure document vault per
  customer and traveller, and MUST alert the owner when a passport enters the expiry warning window. [CU-04]
- **FR-028**: System MUST send automatic SMS or WhatsApp birthday and anniversary greetings to consenting
  customers, using the approved templates. Automatic customer reminders for payments due, missing documents,
  travel dates and visa status changes are out of scope. [CU-06]
- **FR-029**: System MUST use purchase history to support repeat offers and loyalty: authorised staff MUST be
  able to list the customers due for a repeat service — customers who had a confirmed (not refunded or
  cancelled) line of a chosen service type with a travel date in a chosen month one year earlier (for example
  everyone who travelled for Umrah in March last year) — with their last booking, owner and contact consent,
  limited to the staff member's data level, so salespeople can follow up. [CU-07]

#### Vendor management (VN)

- **FR-030**: System MUST keep a vendor directory by type: airline, consolidator, hotel, transport, visa partner,
  hospital, university, Saudi Umrah agent and tour operator. [VN-01]
- **FR-031**: *(Removed 2026-11-24.)* There are no vendor purchases, block seats, allotments or inventory;
  vendor costs are entered per invoice line (FR-037). [VN-02 out of scope]
- **FR-032**: System MUST keep a full ledger per vendor that is filled automatically from sales — vendor cost on
  each invoice line, reissue costs, cancellation charges and vendor refunds — plus vendor payments and vendor
  refunds received; every entry MUST link to its invoice line or payment. [VN-03]
- **FR-032a**: Authorised users MUST be able to enter an opening balance (amount owed to or by the vendor, with an
  as-of date and note) when adding a vendor with an old due; it appears as the first line of the vendor
  ledger and counts in the vendor balance.
- **FR-032b**: Vendor managers MUST be able to record payments made to a vendor (cash, bank transfer, bKash,
  Nagad or card, with amount, date, paying account and reference); a payment reduces the amount owed to that
  vendor. A payment MAY be linked to specific invoice lines or left as a general payment against the balance.
- **FR-033**: System MUST show the balance owed to each vendor and a vendor dues list (with due dates where
  entered, oldest first), and alert the vendor manager and accounts before a vendor payment falls due. [VN-04]
- **FR-034**: Vendor performance (cost comparison, refund and reissue charges, service-issue log) is delivered
  with reports in a later release (Story 8). [VN-05]

#### Sales and invoicing (SL)

- **FR-035**: Owners MUST be able to keep a simple **service list** (for example "Air ticket", "Saudi Umrah visa
  processing", "Hotel booking") with service type, an optional default selling price and an optional default
  vendor, so staff can add a line to an invoice in one or two clicks. Prices remain editable on each line.
- **FR-036**: There is **no quotation and no counter (POS) screen**. A salesperson MUST be able to create an
  invoice directly from a lead or a customer profile on a single screen, applying discounts within their
  role's permitted limit (larger discounts need a manager's approval). [SL-02, SL-03 replaced]
- **FR-037**: Each invoice line MUST hold: service type, description, service details relevant to its type
  (for example PNR, ticket number, airline and route for tickets; country and visa type for visas; hotel and
  dates for hotels), traveller(s), travel date where relevant, quantity, selling price and discount. A line
  MAY name a **vendor and vendor cost** (vendor service) or none (direct service). The vendor cost MAY be
  entered later; until it is, the line shows "vendor cost missing". Profit per line (selling price − vendor
  cost ± reissue and refund amounts) is shown only to roles allowed to see cost and profit. [SL-01, SL-04]
- **FR-038**: System MUST print and share every invoice in **one clear layout** with company branding, showing
  each line with the details for its service type and never showing vendor, vendor cost or profit. [SL-04]
- **FR-038a**: When VAT is switched on, the system MUST calculate VAT on each new invoice (and on reissue
  charges added to it) at the configured rate and show it as a separate line; refunds reverse the VAT on the
  refunded amount; when VAT is off, invoices MUST show no VAT line and no VAT amount.
- **FR-039**: An invoice MUST have one of these statuses, set automatically: **Draft** (being prepared, no
  number, editable, not counted), **Unpaid** (confirmed, nothing paid), **Partially Paid**, **Paid**,
  **Overdue** (shown when the due date has passed and a balance remains), **Cancelled** (confirmed invoice
  cancelled before any money is kept) and **Refunded** (every line refunded and the customer's money settled).
  Invoices MUST support a due date, partial payments and an optional instalment schedule, and raise overdue
  alerts automatically. [SL-05]
- **FR-039a**: Staff MUST be able to finish an invoice with **Save as draft**, **Save and send** (confirm and send
  by WhatsApp or email; customer pays later) or **Save and receive payment** (confirm and record a payment on the
  same screen). Confirming an invoice assigns its number, adds vendor costs to vendor ledgers and moves the
  linked lead to Won.
- **FR-040**: Each invoice line MUST have its own service status — **Confirmed**, **Reissued**, **Refund
  pending**, **Refunded** or **Cancelled** — shown on the invoice and in the customer's service history. [SL-06
  replaced]
- **FR-040a**: **Reissue** — authorised staff MUST be able to reissue a line (for example change a ticket's date
  or route) by entering the new details, the vendor's reissue cost and the customer's reissue charge. The
  vendor cost is added to the vendor ledger, the customer charge is added to the same invoice (raising the
  balance due and resetting the status to Partially Paid or Unpaid as needed), and the old and new details are
  both kept in the line's history. A line can be reissued more than once.
- **FR-040b**: **Refund** — authorised staff MUST be able to start a refund on a line (or a whole invoice) by
  entering the amount the vendor will return and the refund charge Musafir keeps; the system works out the
  customer refund (amount paid for that line − refund charge). A refund needs approval by a user with refund
  approval rights. On approval: the vendor refund is recorded in the vendor ledger as **pending** until it is
  received (as money, or as an adjustment against the vendor balance); the customer refund is **paid out**
  (cash, bank, bKash, Nagad or card, with reference) or **kept as customer credit** for future invoices; the
  line becomes Refunded. Direct services refund only the customer side. [AC-03]
- **FR-040c**: **Cancellation** — a confirmed invoice with no payment MAY be cancelled with a reason; vendor costs
  on its lines are reversed in the vendor ledgers, unless a vendor cancellation charge is entered, which stays
  owed. Confirmed invoices are never deleted or edited after confirmation except through reissue, refund or
  cancellation, each recorded with date, user and reason.
- **FR-041**: Staff MUST be able to record payments received by cash, bank transfer, bKash, Nagad or card, each
  with amount, date, method, receiving account and a reference (transaction ID, cheque or slip number where
  applicable); a payment MAY cover several invoices of the same customer or use customer credit; every payment
  MUST be posted to accounts automatically. The system does not take payments online. [SL-07]
- **FR-042**: System MUST issue a receipt for every payment and a refund note for every customer refund,
  shareable by WhatsApp, SMS or email.
- **FR-043**: Corporate customers MUST be able to have travel requests recorded with an approval step, and all
  bookings for the month MUST be combined into one monthly bill. [Corporate Travel service line — later
  release]

#### Operations (OP)

- **FR-044**: System MUST create an operations case for every confirmed invoice line, using the stage list of its
  service line (see Overview). [OP-01]
- **FR-045**: System MUST attach the matching document checklist to each case automatically and MUST block a case
  from moving past the documents stage while any mandatory item is missing. [OP-02]
- **FR-046**: System MUST let managers assign tasks with due dates to staff, show each user a "my tasks" view,
  and escalate overdue tasks to the assignee's manager. [OP-03]
- **FR-047**: System MUST show a travel calendar of upcoming departures, visa appointments and ticketing time
  limits, filterable by branch, service and officer. [OP-04]
- **FR-048**: System MUST record a reason when a case ends as rejected or cancelled and start the refund
  process where the service's policy allows.

#### Accounts and finance (AC)

Accounting is deliberately simple (clarified 2026-11-24): expense tracking, an expense report and a profit &
loss statement.

- **FR-049**: Accounting MUST NOT use a chart of accounts, journal entries or double-entry bookkeeping. Every
  money figure — customer balance and credit, vendor balance, expense totals, profit — MUST be worked out
  directly from the records staff already create (invoices, reissues, refunds, cancellations, customer
  payments and refund payouts, vendor payments and vendor refunds, opening balances and expenses), so there is
  nothing to post, balance or reconcile. Later modules feed the same simple model: an approved payroll run
  creates salary expenses (Story 9); loan interest paid is an expense, while loan principal, investor capital
  and profit distributions are not (Story 10). [AC-01 simplified]
- **FR-050**: *(Removed 2026-11-24.)* There are no manual journal entries.
- **FR-051**: System MUST produce a customer statement (opening balance, invoices, reissues, refunds,
  payments and payouts with a running balance) that can be shared by WhatsApp or email. Delivered with
  reports (Story 8); the customer ledger itself is on the profile from Release 1 (FR-026). [AC-02]
- **FR-052**: System MUST report refunds by service, vendor, period and reason, including vendor refunds still
  pending. Refund processing itself happens in sales (FR-040b). Delivered with reports (Story 8). [AC-04]
- **FR-053**: *(Removed 2026-11-24.)* No bank statement import or reconciliation. [AC-05 out of scope]
- **FR-054**: Owners MUST be able to keep a short list of **money accounts** (for example "Cash – Dhaka office",
  "City Bank current account", "bKash merchant") with a type (cash, bank, bKash, Nagad, card). Every customer
  payment names the account it was received into; every vendor payment, customer refund payout and expense
  names the account it was paid from. Account balances, cash books and petty-cash books are out of scope.
  [AC-06 simplified]
- **FR-055**: Accounts users MUST be able to record an expense in under a minute on a phone or a desktop with:
  date, category, amount and paid-from money account (required); payee, note, a receipt photo or PDF, and a
  link to an invoice line when the cost belongs to one booking (optional). The branch defaults to the user's
  branch. Each expense gets a number (`EXP-…`). A possible duplicate (same date, amount, category and payee)
  MUST be warned about before saving. Users with permission MAY edit or delete an expense; a deleted expense is
  left out of every report but can be restored, and every change is audited. [AC-07]
- **FR-055a**: Owners and accounts users MUST be able to keep the list of expense categories. Seeded: Office
  rent, Salaries & wages, Utilities, Internet & phone, Marketing & ads, Transport & fuel, Office supplies, Bank &
  wallet charges, Government & licence fees, Staff food & entertainment, Repairs & maintenance, Booking-related
  costs, Other. A category that has expenses can be deactivated but not deleted.
- **FR-055b**: System MUST provide an expense list and an **expense report** for any date range (default: this
  month), filterable by branch, category, money account and recorded-by, showing: total per category with its
  share of the total and the change against the comparison period (the previous calendar month when the
  range is one whole calendar month; otherwise the same number of days immediately before the range);
  month-by-month totals for the last 12 months; and every expense in the range. It MUST be printable and downloadable as a CSV
  spreadsheet that shows the filters used. [AC-07]
- **FR-056**: *(Removed 2026-11-24.)* No fixed-asset register or depreciation. [AC-08 out of scope]
- **FR-057**: System MUST produce a **profit & loss statement** for any date range (default: this month), for all
  branches or one branch, laid out as:
  1. **Sales** by service type = selling price less discount of each line on a confirmed invoice (on the
     invoice date) + reissue customer charges (on the reissue date) − the refunded part of each refunded line's
     price, that is the line's current total minus the refund charge Musafir keeps (on the refund approval
     date), whatever the customer had paid. VAT is excluded; cancelled invoices are excluded.
  2. **Vendor costs** by service type = vendor cost of those lines (on the invoice date) + reissue vendor costs
     (on the reissue date) − vendor refunds (on the refund approval date) + vendor cancellation charges (on the
     cancellation date).
  3. **Gross profit** = Sales − Vendor costs.
  4. **Expenses** by category (on the expense date).
  5. **Net profit** (or **Net loss**) = Gross profit − Expenses.

  The statement MUST show the comparison period (the previous calendar month when the range is one whole
  calendar month; otherwise the same number of days immediately before the range) alongside, warn when lines
  in the period still have "vendor cost missing", list the records behind any figure when it is clicked, show VAT collected as a
  note (not as income), and be printable and downloadable as CSV. The branch statements MUST add up to the
  all-branches statement. Balance sheet and cash flow statement are out of scope. [AC-09 simplified]
- **FR-058**: *(Removed 2026-11-24.)* No period close. The statement always reflects current records;
  corrections to an earlier month change that month and are audited.
- **FR-059**: System MUST show true profit per booking line (selling price − vendor cost, ± reissue and refund
  amounts, − expenses linked to that line) to roles allowed to see cost and profit.
- **FR-059a**: The profit & loss statement MUST be visible only to roles allowed to see profit (by default
  Management/Owner and Accounts Officer). Expenses and the expense report are visible to Accounts Officer and
  Management/Owner, with the role's data level (own, team, branch, company) applied.

#### Investment and loans (IL)

- **FR-060**: System MUST record investors, capital amounts, investment dates and agreed profit-share terms.
  [IL-01]
- **FR-061**: System MUST calculate each investor's profit distribution from the period's net profit (the
  profit & loss statement, FR-057) and their share, and produce an investor statement. [IL-02]
- **FR-061a**: Investors MUST be able to sign in to a simple, read-only investor view that shows only their own
  investments, profit distributions and downloadable statements; they MUST NOT be able to change any data or
  see any other investor or business record. [User roles: Investor portal]
- **FR-062**: System MUST track loans taken and given with lender or borrower, amount, interest and repayment
  schedule. [IL-03]
- **FR-063**: System MUST record instalments received and paid, show outstanding balances, and raise due alerts.
  [IL-04]

#### Human resources (HR)

- **FR-064**: HR users MUST be able to maintain employee profiles with documents, designation, branch and
  reporting line; the reporting line defines each user's team for data-level permissions. [HR-01]
- **FR-065**: System MUST record attendance from manual entry, mobile check-in and biometric devices, and mark
  late arrivals and early departures against the employee's schedule. [HR-02]
- **FR-066**: System MUST support leave types, balances, requests and manager approvals. [HR-03]
- **FR-067**: System MUST run monthly payroll from salary structure, deductions, advances and sales
  commission/incentive rules based on the employee's recorded sales, and produce payslips. Approving a
  payroll run MUST create the matching "Salaries & wages" expenses (FR-055) so the profit & loss includes
  them. [HR-04]
- **FR-068**: Managers MUST be able to set sales targets per employee and period, used in performance reports
  and incentives.

#### Reports and analytics (RP)

- **FR-069**: System MUST provide these reports: sales by service (revenue, volume, margin); customers (new,
  repeat, top-value, inactive); vendor payables; lead loss by reason, source and salesperson; loans
  outstanding, collected and paid; employee performance (leads, conversions, sales, target achievement); daily
  and monthly money in and out (customer payments, vendor payments, refund payouts and expenses); customer
  statements (FR-051); and refunds (FR-052). The profit & loss statement and the expense report are delivered
  earlier, in Story 6 (FR-055b, FR-057). [RP-01 to RP-08]
- **FR-070**: Every report MUST be filterable by date range, branch, service and employee, and exportable to
  Excel and PDF with the applied filters shown. [RP intro]
- **FR-071**: System MUST provide a management dashboard showing today's leads, sales, follow-ups, bookings,
  upcoming trips, pending visas, receivables, payables, revenue, expenses and gross profit. [RP-09]

#### AI agent and business intelligence (AI)

- **FR-072**: The AI agent MUST reply to customers 24/7 on WhatsApp, Messenger and the website in English,
  answering only from the knowledge base. [AI-01]
- **FR-073**: The AI agent MUST extract destination, service, travel date, number of travellers, budget and
  intent from conversations and create or update the lead. [AI-02]
- **FR-074**: The AI agent MUST hand complex or sensitive conversations (complaints, payment disputes, questions
  the knowledge base cannot answer, or a customer asking for a person) to the right employee with the full
  conversation, and tell the customer a person will reply. [AI-03]
- **FR-075**: Every AI conversation MUST be stored on the customer timeline and be reviewable by staff, with AI
  messages clearly marked as AI-generated.
- **FR-076**: The management assistant MUST answer business questions in English from live data,
  state the period and filters it used, and never reveal data beyond the asking user's permissions. [AI-04]
- **FR-077**: System MUST raise proactive alerts for falling conversion, rising refunds, overdue receivables,
  low-margin services and pending vendor refunds, each with the figures behind it. [AI-05]
- **FR-078**: System MUST suggest next-best actions to each salesperson: due follow-ups, upsell opportunities
  (for example travel insurance with a visa) and priority leads. [AI-06]

#### Language, money and usability (cross-cutting)

- **FR-079**: The interface, printed documents, message templates, greetings and AI replies MUST be in English
  only; no language switch is provided.
- **FR-080**: All money MUST be recorded and shown in Bangladeshi Taka (for example ৳1,500) with exact
  two-decimal precision. Vendor costs paid in foreign currency (for example USD to airlines or SAR to Saudi
  Umrah partners) are converted to BDT by staff and entered in BDT only; the system does not record foreign
  currency amounts or exchange rates.
- **FR-081**: Every staff screen MUST be usable on a mobile phone for staff on the move.
- **FR-082**: System MUST allow new branches, services, users and roles to be added through configuration
  without redesign.

### Key Entities *(include if feature involves data)*

- **Company / Branch**: the business and its locations; branding, licences and IATA/ATAB details; every
  transaction belongs to a branch.
- **User / Role / Permission**: a staff member (or investor) with a role defining module, action and data level;
  linked to an Employee.
- **Lead**: a sales opportunity with source, service, stage, score, owner, follow-ups and loss reason; linked to
  a Customer.
- **Customer**: an individual, family group or corporate account with contact details, consent, ledger and
  timeline; has many Travellers.
- **Traveller**: a person who travels (customer or family/corporate member) with passport and NID details.
- **Document**: a file in the vault (passport, photo, bank statement, NID, visa) with type, expiry date and
  owner.
- **Interaction**: one message, call, email, note or AI exchange on a customer or lead timeline, with channel
  and author.
- **Channel Account**: a connected business messaging account (the WhatsApp business number, the Facebook page
  for Messenger) that messages are received on and sent from.
- **Conversation**: the ongoing chat between one contact and one channel account, linked to a customer and its
  leads, with owner, unread state per user and the time the free-reply window closes.
- **Message**: one item in a conversation — direction (in/out), type (text, image, document, voice, video,
  template, other), content or file, sender, time sent and delivery status; an internal note is a message that
  is never sent. Every message also shows on the timeline as an Interaction.
- **Follow-up / Task**: a dated action assigned to a user, linked to a lead, customer or case, with status and
  escalation.
- **Service List Item**: a service Musafir sells, with type and optional default price and default vendor.
- **Invoice**: one bill per customer booking with a status, due date, optional instalments, VAT when on, and one
  or more lines.
- **Invoice Line**: one service sold — type, details, traveller, price, discount, optional vendor and vendor
  cost, service status, and its history of reissues and refunds.
- **Reissue**: a change to a line with new details, vendor reissue cost and customer reissue charge.
- **Refund**: a cancellation of a line with vendor refund (pending/received/adjusted), refund charge, customer
  refund (paid out or kept as credit) and approval.
- **Payment / Receipt**: money received from a customer by a given method, applied to one or more invoices.
- **Vendor Payment**: money paid to a vendor, reducing the balance owed.
- **Booking / Service Case**: a confirmed service for one or more travellers, following its service line's
  stages, with checklist, tasks, deadlines and linked emails.
- **Checklist Template**: country- and service-specific list of required documents, each mandatory or optional.
- **Knowledge Base Article**: a visa rule, package detail, FAQ, policy or fee used by staff and the AI agent.
- **Message Template**: an English template for invoices, receipts, refund notes, vouchers, SMS, WhatsApp or
  email.
- **Vendor**: a supplier of a given type with contacts, opening balance and ledger (later: stored credentials
  and issue log).
- **Corporate Travel Request**: a corporate customer's request with approver and status, rolled into a monthly
  bill.
- **Money Account**: a named place money is received into or paid from (cash, bank, bKash, Nagad, card); a
  label on payments and expenses, with no balance of its own.
- **Expense Category**: a named group of expenses (for example Office rent, Salaries & wages).
- **Expense**: money spent, with number, date, category, amount, money account, branch, and optional payee,
  note, receipt file and linked invoice line.
- **Profit & Loss Statement**: not stored; worked out for a chosen period and branch from sales, vendor costs
  and expenses.
- **Investor / Investment / Profit Distribution**: investors, capital and share terms, and period payouts.
- **Loan / Instalment**: money borrowed or lent with schedule, interest and payments.
- **Employee / Attendance / Leave / Payroll Run / Payslip / Sales Target**: HR records tied to users and sales
  performance.
- **AI Conversation / Insight Alert**: AI exchanges with customers or staff, handovers, and proactive alerts.
- **Audit Entry**: an immutable record of who did what, when, with old and new values.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 100% of enquiries arriving through connected channels (WhatsApp and Messenger in the first
  release) appear as leads within 1 minute, with source recorded.
- **SC-002**: Fewer than 5% of scheduled follow-ups are overdue by more than 24 hours, measured weekly, within
  three months of launch.
- **SC-003**: Every lost lead (100%) has a recorded loss reason.
- **SC-004**: Any authorised employee can find a customer and see their full profile, bookings, balance and
  timeline in under 10 seconds.
- **SC-005**: Creating an invoice with two service lines and recording payment on the same screen takes under
  3 minutes.
- **SC-006**: Recording a reissue or starting a refund on an invoice line takes under 2 minutes.
- **SC-007**: Common screens load in under 2 seconds and reports covering one year of data complete in under 10
  seconds.
- **SC-008**: The service is available 99.5% of the time each month, with daily backups and a restore tested at
  least once per quarter.
- **SC-009**: Every figure on the profit & loss statement and the expense report equals the sum of the records
  listed behind it (100% in sampled checks), and the branch statements add up exactly to the all-branches
  statement; no accounting data is entered twice.
- **SC-010**: A month's profit & loss statement and expense report are available the moment the month ends,
  with no closing work.
- **SC-011**: No service case advances past the documents stage with a mandatory document missing (0
  occurrences in audit).
- **SC-012**: 100% of vendor costs, reissue costs and vendor refunds entered on invoices appear in the right
  vendor's ledger, and each vendor's balance always equals the sum of its ledger entries.
- **SC-013**: The AI agent answers at least 70% of routine customer questions without human handover, and its
  answers match the knowledge base in at least 95% of sampled conversations.
- **SC-014**: Median first response to a new customer message is under 5 minutes, at any hour.
- **SC-015**: Management assistant answers to standard figures (sales, receivables, payables, profit for a
  period) match the corresponding report exactly.
- **SC-016**: 0 incidents of a user viewing records, cost, profit, salary or identity data outside their
  permissions, verified by periodic access review of the audit trail.
- **SC-017**: Staff manage daily work without spreadsheets for leads, bookings, invoices, payables and expenses
  within three months of launch (confirmed by management review).
- **SC-018**: A trained accounts officer records an expense, including a receipt photo, in under 1 minute on a
  phone.
- **SC-019**: 100% of WhatsApp and Messenger messages received on connected accounts appear in the right
  conversation within 1 minute, with none missing or duplicated (verified by sampled comparison with the
  channel's own history).
- **SC-020**: Staff can open a conversation from the inbox and send a reply in under 30 seconds, and 99% of
  replies sent inside the reply window are delivered to the customer within 1 minute.
- **SC-021**: Within one month of launch, at least 90% of replies to WhatsApp and Messenger leads are sent from
  the dashboard rather than from personal phones (measured by management review against the channels'
  history).

## Assumptions

- **Scope of this specification**: the specification covers the whole platform as described in the PRD,
  ordered by priority. The first release contains the P1 stories only (Stories 1–6: company setup and access,
  CRM, customers, invoicing with refunds and reissues, vendor ledgers, and expenses with profit & loss). P2
  and P3 stories follow in later increments and may be split into their own specifications during planning.
- **Single company, many branches**: one company (Musafir Tours) with multiple branches; every transaction and
  expense is tagged to a branch, so branch-level reports are filters, not separate books.
- **Simple accounting, not an accounting package**: the system tracks expenses and shows profit & loss; it does
  not keep double-entry books. Statutory accounts (balance sheet, tax and VAT returns, audit) are prepared by
  Musafir's external accountant from the downloaded profit & loss, expense report and payment lists.
- **Data levels**: "team" is defined by the HR reporting line; a branch data level is added between team and
  company because the PRD reports by branch.
- **No customer self-service portal**: customers interact through messaging channels and shared documents; only the simple read-only investor portal gives external people sign-in access.
- **Messaging accounts are connected to the system**: the business WhatsApp number is connected through the
  official WhatsApp Business Platform and the Facebook page through Messenger's official business connection,
  so the system receives every incoming message and sends replies on them. Messages typed directly on a phone
  app outside the dashboard are not guaranteed to be synced, so staff are expected to reply from the dashboard.
  Older chats from before the connection are not imported (consistent with the fresh start).
- **Phone calls are logged manually**: no telephony integration is listed in the PRD, so call leads and call
  notes are entered by staff.
- **Service business, no stock**: Musafir buys each vendor service for a specific booking; there are no
  quotations, no counter (POS) screen, no block seats, allotments or inventory.
- **Payments are recorded manually**: customers pay by cash, bank, bKash, Nagad or card outside the system, and
  staff record each payment with its reference; no payment gateway is connected.
- **Sign-in**: email and password only. The super admin is the owner's account (Management role with full
  user-administration rights); it resets forgotten passwords and passes the new password to the user in
  person or by phone.
- **Air ticketing without GDS integration at first**: GDS/consolidator search and issue are a later phase (as
  stated in the PRD); until then PNRs, ticket numbers and time limits are recorded manually.
- **Corporate approvals recorded by staff**: corporate travel approvals are recorded by Musafir staff (for
  example from the client's approval email); corporate clients do not sign in.
- **Payroll scope**: payroll covers salary structure, deductions, advances and commissions; statutory tax and
  provident fund calculations are entered as configurable deductions rather than computed by law.
- **Duplicate handling**: exact identifier matches are linked automatically; conflicting matches are never
  merged without staff confirmation.
- **Retention**: business and financial records are kept for at least the Bangladeshi statutory minimum
  (assumed 6 years); identity documents of inactive customers are kept for the same period unless the
  customer asks for deletion where law allows.
- **Language**: English only, for staff screens and everything sent to customers. Bangla is out of scope.
- **Dependencies**: WhatsApp Business account, Facebook/Instagram business pages, an SMS gateway, email
  mailboxes, and biometric attendance devices with export capability are
  provided by Musafir Tours.
- **Out of scope**: quotations, a counter (POS) screen, inventory and vendor purchases, two-factor sign-in and
  self-service password reset, live GDS/consolidator ticket search
  and issue (later phase), a customer mobile app,
  public online booking/checkout on the website, online payment links or any payment gateway,
  foreign-currency accounting, double-entry accounting (chart of accounts, journals, trial balance), bank
  reconciliation, cash and bank balances, balance sheet, cash flow statement, fixed assets and depreciation,
  period close, any investor portal feature beyond read-only viewing of the investor's own
  records, and bulk import of historical customers, leads,
  bookings or transactions (the system starts fresh; old dues are entered as opening balances).
