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
**Lead → Customer & Requirement → Quotation & Follow-up → Booking & Payment → Documents & Operations →
Vendor & Service Delivery → Support & Feedback → (repeat sale)**.

The platform covers eight service lines, each with its own workflow on top of shared CRM, sales and accounts:

| Service line | Workflow stages | Key vendors |
|---|---|---|
| Air Ticketing | Search → Quote → Hold/PNR → Issue → Reissue/Refund | Airlines, GDS, consolidators |
| Visa Processing | Inquiry → Checklist → Documents → Verification → Submission → Approved/Rejected → Delivery | Embassies, VFS, visa partners |
| Tour Packages | Enquiry → Itinerary → Quotation → Booking → Pre-departure → Trip → Feedback | Tour operators, transport, guides |
| Hotel Booking | Request → Availability → Quote → Confirm → Voucher | Hotels, bed banks |
| Hajj & Umrah | Registration → Package → Documents → Visa → Flight & Hotel → Departure → Return | Ministry agents, Saudi partners |
| Medical Tourism | Enquiry → Hospital selection → Appointment → Medical visa → Travel → Follow-up | Hospitals, attendant services |
| Study Abroad | Counselling → University shortlist → Application → Offer → Student visa → Departure | Universities, agents |
| Corporate Travel | Account setup → Travel request → Approval → Booking → Monthly billing | Airlines, hotels |

### User roles

| Role | Primary access |
|---|---|
| Management / Owner | Everything, company-wide dashboards, AI insights |
| Sales Manager | Team leads, quotations, targets, reports |
| Sales Executive | Own leads, customers, quotations, invoices |
| Operations Officer | Assigned visa, ticket, tour, hotel and Umrah cases |
| Accounts Officer | Ledgers, payments, refunds, bank, reports |
| Vendor Manager | Vendors, purchases, inventory, payables |
| HR Officer | Employees, attendance, leave, payroll |
| Customer Support | Customer queries, service status, complaints |
| Investor (simple read-only portal) | Own investment and profit statements only |

Permissions follow the rule **Module → Action → Data Level**: a Sales Executive sees only their own leads, a
Sales Manager sees the team's leads, and Management sees the whole company.

## Clarifications

### Session 2026-11-23

- Q: Which user stories make up the first release? → A: P1 only (Stories 1–4); P2 and P3 follow in later
  increments.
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

## User Scenarios & Testing *(mandatory)*

Stories are ordered by business priority. P1 stories together form the minimum viable platform (a salesperson
can capture a lead, build a customer profile, quote, invoice and collect money under proper access control).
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
and any other source are entered by staff. Each lead lands in one pipeline (New → Contacted → Requirement Collected → Qualified → Quotation Sent →
Follow-up/Negotiation → Won or Lost with reason), is assigned to a salesperson, scored HOT/WARM/COLD, and
followed up on schedule until it is won or lost.

**Why this priority**: Growing sales by never losing a lead is the first business objective in the PRD.

**Independent Test**: Send a WhatsApp message to the business number and enter one walk-in lead manually;
confirm both appear in the pipeline with source tags, are assigned by the configured rule, can be moved through every
stage on the board, and cannot be marked Lost without a reason; confirm an overdue follow-up raises an alert.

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
5. **Given** a customer has opted in to messaging and has an invoice due in 3 days, **When** the reminder
   schedule runs, **Then** a payment reminder is sent by SMS or WhatsApp using the approved template.
6. **Given** a Customer Support user opens a profile, **When** the document vault is shown, **Then** identity
   documents are visible only if the role is authorised to view them.

---

### User Story 4 - Quote, invoice and collect payment (Priority: P1)

A salesperson builds a branded quotation with one or more options and a validity date, converts the accepted
option to a service-specific invoice in one click, and records full or partial payments received by cash,
bank, bKash, Nagad or card. A counter (POS) screen lets staff sell any service quickly,
including from available inventory such as group seats or hotel allotments.

**Why this priority**: This is where revenue is created; without it the platform cannot replace current
invoicing.

**Independent Test**: Create a quotation with two options, convert option B to an invoice, take a partial cash
payment and then record the balance as a bKash payment with its transaction ID; confirm the invoice moves to
Paid, the customer balance updates and both payments show their method and reference.

**Acceptance Scenarios**:

1. **Given** a quotation with options A and B valid until a set date, **When** the customer accepts option B,
   **Then** one click creates an invoice with option B's items, prices, markup and service charge.
2. **Given** a quotation whose validity date has passed, **When** a salesperson tries to convert it, **Then** the
   system warns that it has expired and requires the prices to be confirmed or the quotation re-issued.
3. **Given** a visa invoice and a ticket invoice, **When** each is printed, **Then** each uses its own
   service-specific format and the company's branding.
4. **Given** an invoice of ৳80,000 with two instalment due dates, **When** the first due date passes unpaid,
   **Then** the invoice is flagged overdue and the owner and customer receive reminders.
5. **Given** a customer has paid ৳20,000 by bKash, **When** staff record the payment with the bKash transaction
   ID against the invoice, **Then** the invoice balance reduces by ৳20,000 and a receipt is issued to the
   customer.
6. **Given** VAT is switched on at 15% in company settings, **When** a ৳10,000 invoice is issued, **Then** the
   invoice shows a separate VAT line of ৳1,500; **and given** VAT is switched off, the same invoice shows no
   VAT line.
7. **Given** a group-ticket inventory holds 10 seats, **When** 2 seats are sold on the POS, **Then** available
   inventory shows 8 seats.

---

### User Story 5 - Run every service case to completion (Priority: P2)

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

### User Story 6 - Keep the books automatically (Priority: P2)

Sales, purchases, refunds, payments and expenses post automatically to a double-entry ledger. Accounts staff
manage client ledgers, refunds, cash, bank and mobile wallets, expenses and fixed assets, reconcile bank
statements, and produce the income statement, balance sheet and cash flow without re-entering data.

**Why this priority**: "Control money" is a core objective; management needs true profit per booking. It
depends on sales (P1) and vendor purchases (Story 7) generating transactions.

**Independent Test**: Record a sale, a vendor purchase, a customer payment, an expense and a refund; confirm
balanced journal entries are created for each, the trial balance is in balance, and the profit and loss
statement reflects them.

**Acceptance Scenarios**:

1. **Given** an invoice is issued, **When** it is saved, **Then** a balanced journal entry is posted to
   receivables and the relevant service revenue account without manual entry.
2. **Given** a customer requests a refund on a cancelled ticket, **When** the refund is approved by an
   authorised user, **Then** the vendor refund is tracked separately and the customer payout is recorded and
   posted to accounts.
3. **Given** a bank statement is imported, **When** reconciliation runs, **Then** matching system transactions
   are paired and unmatched lines are listed for review.
4. **Given** a customer requests a statement, **When** accounts staff share it, **Then** the client ledger
   statement is sent by WhatsApp or email.
5. **Given** a month has ended, **When** management opens the financial statements, **Then** the income
   statement, profit and loss, balance sheet and cash flow are available for that period by company and by
   branch.
6. **Given** a fixed asset with a depreciation method and useful life, **When** a period closes, **Then**
   depreciation is posted for that period.

---

### User Story 7 - Manage vendors, purchases and payables (Priority: P2)

Vendor managers keep a directory of every supplier by type, record block seats, hotel allotments and
pre-purchased packages as purchases that become sellable inventory, track what Musafir owes each vendor with
due dates and ageing, and compare vendor cost, commission and service issues.

**Why this priority**: Vendor cost is half of the profit equation and payables must not be missed. It feeds
inventory for sales and entries for accounts.

**Independent Test**: Add an airline consolidator, record a purchase of 20 group seats on credit, sell 5 of
them, and confirm inventory shows 15, the vendor ledger shows the debt, and the payable appears in ageing with
its due date.

**Acceptance Scenarios**:

1. **Given** a vendor manager records a purchase of 20 group seats, **When** the purchase is saved, **Then** 20
   seats become available inventory with the vendor, cost and quantity.
2. **Given** a vendor payable is due in 3 days, **When** the reminder schedule runs, **Then** the vendor manager
   and accounts are alerted.
3. **Given** several vendors supply the same route, **When** a manager opens vendor performance, **Then** cost,
   commission earned and logged service issues are compared side by side.
4. **Given** a booking used a vendor service, **When** the vendor ledger is opened, **Then** the related debit or
   credit is linked to that booking.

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
conversion, rising refunds, overdue receivables, low-margin services, idle inventory) and suggests next-best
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
- **Last unit sold twice**: two counters try to sell the last group seat at the same moment — only one sale
  succeeds; the other is told the inventory is no longer available.
- **Expired quotation accepted**: conversion is blocked until prices are reconfirmed or the quotation is
  re-issued.
- **Same payment recorded twice**: when a payment is entered with a transaction reference already recorded for
  the same method, the system warns of a possible duplicate before saving.
- **Overpayment**: any amount above the invoice balance is kept as customer credit and shown on the ledger.
- **Issued invoice needs to change**: issued invoices are never deleted; they are cancelled or adjusted through
  a credit note so the ledger stays complete.
- **Refund mismatch**: when the vendor refunds less than the amount refunded to the customer, the difference is
  recorded as a loss against that booking.
- **Closed accounting period**: entries cannot be posted into a closed period; corrections go into the open
  period with a reference to the original.
- **Ticketing time limit passes**: a held booking whose time limit passes without issue is flagged expired, and
  any reserved inventory is released.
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
- **Customer withdraws consent**: all automated SMS, WhatsApp and email reminders stop immediately for that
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
- **FR-006**: System MUST store vendor credentials and passport/NID numbers encrypted. Uploaded documents are
  stored as normal (unencrypted) files in private storage that is never publicly reachable, and are shown only
  to roles authorised to view them; viewing a document is not audited.
- **FR-007**: System MUST soft-delete business records (leads, customers, bookings, invoices, payments,
  vendors, employees) so they can be restored, and MUST never remove issued invoices or posted payments.
- **FR-008**: System MUST record customer consent for marketing and reminder messages and MUST NOT send
  automated messages to customers without it.

#### Company settings (CS)

- **FR-009**: Owners MUST be able to maintain the company profile and branches — logo, addresses, trade licence,
  IATA/ATAB details — which appear on invoices, quotations and vouchers. [CS-06]
- **FR-010**: Authorised users MUST be able to connect dedicated visa mailboxes so that incoming embassy and
  partner emails are logged and linked to the matching visa case; unmatched emails go to a review queue.
  [CS-01]
- **FR-011**: System MUST store airline, GDS, consolidator, VFS, embassy-portal and visa-partner credentials,
  visible only to authorised roles, with an access history. [CS-02, CS-03]
- **FR-012**: Authorised users MUST be able to maintain country- and service-specific document checklists (for
  example Schengen tourist visa, Umrah, student visa) with each item marked mandatory or optional. [CS-04]
- **FR-013**: Authorised users MUST be able to maintain a knowledge base of visa rules, package details, FAQs,
  policies and fees, which is the only source the AI agent uses to answer customers. [CS-05]
- **FR-014**: Authorised users MUST be able to maintain invoice, quotation, voucher, SMS, WhatsApp and email
  templates in English. [CS-07]
- **FR-014a**: Owners MUST be able to switch VAT on or off in company settings and set the VAT rate; a change
  applies only to invoices issued after it, never to invoices already issued.

#### CRM and lead management (CRM)

- **FR-015**: System MUST create leads automatically from WhatsApp and Facebook Messenger in the first
  release, and allow fast manual entry for every other source (phone calls, walk-in visits, website, Instagram,
  email, referrals); every lead MUST carry its source channel and any referral or campaign tag. [CRM-01]
- **FR-015a**: Lead channels MUST be pluggable: adding a new automatic channel later (for example website forms,
  Instagram or email) MUST NOT require changes to the lead pipeline, assignment, scoring or timeline.
- **FR-016**: System MUST show leads in a board (Kanban) view and a list view across the stages New, Contacted,
  Requirement Collected, Qualified, Quotation Sent, Follow-up/Negotiation, Won and Lost. [CRM-02]
- **FR-017**: System MUST require a loss reason from a configurable list before a lead can be marked Lost.
  [CRM-02]
- **FR-018**: System MUST match new leads and customers against existing records by phone number, email and
  passport number, link exact matches, and flag conflicting matches for staff to resolve. [CRM-03]
- **FR-019**: System MUST show all WhatsApp, Messenger, SMS, email and call notes for a lead or customer on one
  timeline, and allow staff to reply on the original channel from that timeline. [CRM-04]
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
- **FR-028**: System MUST send automatic SMS or WhatsApp reminders for payments due, missing documents, travel
  dates, visa status changes and birthdays/anniversaries, using the approved templates. [CU-06]
- **FR-029**: System MUST use purchase history to support repeat offers and loyalty, including listing
  customers due for a repeat service (for example last year's Umrah travellers). [CU-07]

#### Vendor management (VN)

- **FR-030**: System MUST keep a vendor directory by type: airline, consolidator, hotel, transport, visa partner,
  hospital, university, Saudi Umrah agent and tour operator. [VN-01]
- **FR-031**: Vendor managers MUST be able to record block/group seats, hotel allotments and pre-purchased
  packages as vendor purchases that create sellable inventory. [VN-02]
- **FR-032**: System MUST keep a full debit/credit ledger per vendor, with each entry linked to its booking or
  purchase. [VN-03]
- **FR-032a**: Authorised users MUST be able to enter an opening balance (amount owed to or by the vendor, with an
  as-of date and note) when adding a vendor with an old due; it appears as the first line of the vendor
  ledger and in payables ageing.
- **FR-033**: System MUST show vendor payables with due dates and ageing, and send payment reminders before they
  fall due. [VN-04]
- **FR-034**: System MUST compare vendors by cost, track commission earned from each, and keep a service-issue
  log per vendor. [VN-05]

#### Sales and invoicing (SL)

- **FR-035**: System MUST list available inventory (group tickets, hotel rooms, packages) with vendor, cost and
  remaining quantity. [SL-01]
- **FR-036**: System MUST provide a counter (POS) screen where staff can sell any service, apply discounts
  within their permitted limit, and take payment in one flow. [SL-02]
- **FR-037**: Salespeople MUST be able to create branded quotations with multiple options and a validity date,
  send them to the customer, and convert the accepted option to an invoice in one action. [SL-03]
- **FR-038**: System MUST produce separate invoice formats for ticket, visa, tour, hotel, Hajj/Umrah, medical and
  study services, each showing markup and service charge as configured. [SL-04]
- **FR-038a**: When VAT is switched on, the system MUST calculate VAT on each new invoice at the configured rate
  and show it as a separate line; when VAT is off, invoices MUST show no VAT line and no VAT amount.
- **FR-039**: System MUST support partial payments, instalment schedules and due dates on invoices, and raise
  overdue alerts automatically. [SL-05]
- **FR-040**: System MUST reduce inventory automatically when inventory items are sold and restore it when a sale
  is cancelled, and MUST never sell more units than are available. [SL-06]
- **FR-041**: Staff MUST be able to record payments received by cash, bank transfer, bKash, Nagad or card, each
  with amount, date, method, receiving account and a reference (transaction ID, cheque or slip number where
  applicable); every payment MUST be posted to accounts automatically. The system does not take payments
  online. [SL-07]
- **FR-042**: System MUST issue a receipt for every payment, shareable by WhatsApp, SMS or email.
- **FR-043**: Corporate customers MUST be able to have travel requests recorded with an approval step, and all
  bookings for the month MUST be combined into one monthly bill. [Corporate Travel service line]

#### Operations (OP)

- **FR-044**: System MUST create an operations case for every confirmed booking, using the stage list of its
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

- **FR-049**: System MUST provide a standard chart of accounts and post balanced double-entry journal entries
  automatically from sales, purchases, payments, refunds, expenses, payroll, depreciation, investments and
  loans. [AC-01]
- **FR-050**: Accounts users MUST be able to post manual journal entries, which MUST balance before they can be
  saved.
- **FR-051**: System MUST keep a receivables ledger per customer and produce statements that can be shared by
  WhatsApp or email. [AC-02]
- **FR-052**: System MUST handle refunds as request → approval → vendor refund tracking → customer payout, and
  report refunds by service, vendor, period and reason. [AC-03, AC-04]
- **FR-053**: Accounts users MUST be able to import or enter bank statement lines and match them with system
  transactions, with unmatched items listed. [AC-05]
- **FR-054**: System MUST keep a daily cash book, petty cash, bank accounts and mobile wallet balances. [AC-06]
- **FR-055**: System MUST record office and operational expenses by category and branch. [AC-07]
- **FR-056**: System MUST keep a fixed-asset register and calculate and post depreciation. [AC-08]
- **FR-057**: System MUST produce the income statement, profit and loss, balance sheet and cash flow statement
  for any period, for the company and per branch. [AC-09]
- **FR-058**: Accounts users MUST be able to close a period, after which no entries can be posted into it.
- **FR-059**: System MUST show true profit per booking (selling price minus vendor cost, refunds and directly
  linked expenses) to authorised roles.

#### Investment and loans (IL)

- **FR-060**: System MUST record investors, capital amounts, investment dates and agreed profit-share terms.
  [IL-01]
- **FR-061**: System MUST calculate each investor's profit distribution from period profit and their share, and
  produce an investor statement. [IL-02]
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
  commission/incentive rules based on the employee's recorded sales, and produce payslips. [HR-04]
- **FR-068**: Managers MUST be able to set sales targets per employee and period, used in performance reports
  and incentives.

#### Reports and analytics (RP)

- **FR-069**: System MUST provide these reports: sales by service (revenue, volume, margin); customers (new,
  repeat, top-value, inactive); vendor payables; lead loss by reason, source and salesperson; profit and loss by
  company, branch and service; loans outstanding, collected and paid; employee performance (leads,
  conversions, sales, target achievement); and daily and monthly cash inflow/outflow. [RP-01 to RP-08]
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
  low-margin services and idle inventory, each with the figures behind it. [AI-05]
- **FR-078**: System MUST suggest next-best actions to each salesperson: due follow-ups, upsell opportunities
  (for example travel insurance with a visa) and priority leads. [AI-06]

#### Language, money and usability (cross-cutting)

- **FR-079**: The interface, printed documents, message templates, reminders and AI replies MUST be in English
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
- **Follow-up / Task**: a dated action assigned to a user, linked to a lead, customer or case, with status and
  escalation.
- **Quotation**: priced options for a customer with validity date; converts to an Invoice.
- **Invoice**: a service-specific bill with line items, markup, service charge, instalments, due dates and
  status.
- **Payment / Receipt**: money received from a customer by a given method, applied to one or more invoices.
- **Booking / Service Case**: a confirmed service for one or more travellers, following its service line's
  stages, with checklist, tasks, deadlines and linked emails.
- **Checklist Template**: country- and service-specific list of required documents, each mandatory or optional.
- **Knowledge Base Article**: a visa rule, package detail, FAQ, policy or fee used by staff and the AI agent.
- **Message Template**: an English template for invoices, quotations, vouchers, SMS, WhatsApp or email.
- **Vendor**: a supplier of a given type with contacts, stored credentials, ledger, commission terms and issue
  log.
- **Vendor Purchase / Inventory Item**: seats, rooms or packages bought from a vendor with cost, quantity and
  remaining quantity.
- **Corporate Travel Request**: a corporate customer's request with approver and status, rolled into a monthly
  bill.
- **Account / Journal Entry**: chart-of-accounts entries and balanced debit/credit postings by period and branch.
- **Refund**: a request with approval, vendor refund status and customer payout, linked to its booking.
- **Cash, Bank and Wallet Account**: where money is held, with daily balances and reconciliation status.
- **Expense / Fixed Asset**: operating costs by category and branch; assets with depreciation schedule.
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
- **SC-005**: A counter sale (select service, apply discount, take payment, print receipt) takes under 3 minutes.
- **SC-006**: Converting an accepted quotation to an invoice takes under 1 minute.
- **SC-007**: Common screens load in under 2 seconds and reports covering one year of data complete in under 10
  seconds.
- **SC-008**: The service is available 99.5% of the time each month, with daily backups and a restore tested at
  least once per quarter.
- **SC-009**: 100% of sales, purchases, payments, refunds and expenses produce balanced accounting entries
  without manual double entry; the trial balance is always in balance.
- **SC-010**: Monthly financial statements are available within 3 working days of month end.
- **SC-011**: No service case advances past the documents stage with a mandatory document missing (0
  occurrences in audit).
- **SC-012**: No inventory item is sold beyond its available quantity (0 oversell incidents).
- **SC-013**: The AI agent answers at least 70% of routine customer questions without human handover, and its
  answers match the knowledge base in at least 95% of sampled conversations.
- **SC-014**: Median first response to a new customer message is under 5 minutes, at any hour.
- **SC-015**: Management assistant answers to standard figures (sales, receivables, payables, profit for a
  period) match the corresponding report exactly.
- **SC-016**: 0 incidents of a user viewing records, cost, profit, salary or identity data outside their
  permissions, verified by periodic access review of the audit trail.
- **SC-017**: Staff manage daily work without spreadsheets for leads, bookings, invoices and payables within
  three months of launch (confirmed by management review).

## Assumptions

- **Scope of this specification**: the specification covers the whole platform as described in the PRD,
  ordered by priority. The first release contains the P1 stories only (Stories 1–4: company setup and access,
  CRM, customers, quotation/invoicing/payments). P2 and P3 stories follow in later increments and may be split
  into their own specifications during planning.
- **Single company, many branches**: one company (Musafir Tours) with multiple branches; books are kept once
  for the company with every transaction tagged to a branch, so branch-level statements are views, not
  separate books.
- **Data levels**: "team" is defined by the HR reporting line; a branch data level is added between team and
  company because the PRD reports by branch.
- **No customer self-service portal**: customers interact through messaging channels and shared documents; only the simple read-only investor portal gives external people sign-in access.
- **Phone calls are logged manually**: no telephony integration is listed in the PRD, so call leads and call
  notes are entered by staff.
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
- **Out of scope**: two-factor sign-in and self-service password reset, live GDS/consolidator ticket search
  and issue (later phase), a customer mobile app,
  public online booking/checkout on the website, online payment links or any payment gateway,
  foreign-currency accounting, any investor portal feature beyond read-only viewing of the investor's own
  records, and bulk import of historical customers, leads,
  bookings or transactions (the system starts fresh; old dues are entered as opening balances).
