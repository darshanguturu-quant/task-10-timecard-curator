# Product Requirements Document (PRD)
## Task 10: Timecard Curator — Hybrid Rules Engine + LLM Judgment

---

## 1. Executive Summary & Objective

The **Timecard Curator** is an enterprise-grade, agentic time and attendance curation system engineered to automate the collection, validation, disambiguation, exception resolution, and payroll export of employee timesheets. 

Inspired by platforms like **Jibble**, **Gusto**, and **ADP**, the system solves the operational nightmare that payroll managers face at every pay period: missing clock-outs, overlapping shifts, unapproved overtime, ambiguous manual notes, unlogged leave, and missed submission deadlines.

To deliver zero-defect payroll reliability while dramatically reducing administrative burden, the system implements a strict **Hybrid Architecture**:
1. **Deterministic Rules Engine**: Governs 100% of arithmetic calculations, shift schedules, holiday calendars, leave balances, overtime thresholds, missing punch detection, and export schema compliance. Under no circumstances is an LLM ever used for mathematical calculations or final data validation.
2. **Cognitive LLM Judgment Layer**: Interprets ambiguous natural-language entry notes (e.g., *"worked through lunch on Acme deploy, left around 5:15 PM"*), generates context-aware reminders to employees, recommends escalation pathways to line managers, and synthesizes concise anomaly briefs for payroll approvals.
3. **Mandatory Human-in-the-Loop (HITL) Gate**: Enforces explicit human approval before any payroll file is finalized or released for disbursement.
4. **Immutable Audit Trail**: Captures an append-only, tamper-evident log of every punch, automated flag, LLM recommendation, manual adjustment, employee reminder, and managerial sign-off.

### Primary Success Metrics
- **Mathematical Accuracy**: 100% deterministic payroll calculation accuracy. Zero tolerance for hallucinated or approximated hours/wages.
- **Exception Resolution Rate**: >85% of ambiguous notes resolved through automated LLM proposal + human one-click signoff.
- **Latency**: Sub-second (<100ms) validation and rule evaluation for standard timesheets; <2.5s for LLM-assisted disambiguation.
- **Operational Cost**: <$0.01 per employee pay period by restricting LLM calls strictly to genuine anomalies and reminder drafting.
- **Audit Compliance**: 100% traceability from raw punch to final payroll line item.

---

## 2. User Personas & Core Workflows

| Persona | Role & Core Needs | Typical Touchpoints |
| :--- | :--- | :--- |
| **Employee** | Submits clock-ins/outs, breaks, and notes; receives timely, empathetic reminders for missed punches; reviews proposed adjustments. | Slack/Email notification, mobile/web punch, correction response. |
| **Direct Manager** | Reviews team exceptions, authorizes overtime, approves leave, and resolves escalated unacknowledged timecard issues. | Exception triage dashboard, automated escalation alerts, 1-click approvals. |
| **Payroll Administrator** | Oversees pay period close, reviews exception summaries, validates overtime/holiday policies, signs off final payroll batch, and exports to Gusto/ADP/QuickBooks. | Period close dashboard, audit ledger viewer, payroll export generator (CSV/JSON). |
| **Auditor / HR Compliance** | Inspects modification logs, FLSA compliance, wage/hour rule enforcement, and approval chains. | Immutable audit trail query, compliance report export. |

---

## 3. Scope of System Capabilities

### 3.1 Deterministic Rules Engine (Core)
- **Timecard Parsing & Ingestion**: Ingests timesheets from JSON, CSV, or API payloads containing employee ID, timestamp, punch type (`CLOCK_IN`, `CLOCK_OUT`, `BREAK_START`, `BREAK_END`), project/task tags, and user notes.
- **Punch Sequence Validation**: Identifies impossible state sequences (e.g., consecutive `CLOCK_IN`s without `CLOCK_OUT`, `BREAK_START` before `CLOCK_IN`, `BREAK_END` without `BREAK_START`, negative duration).
- **Schedule, Holiday & Leave Alignment**:
  - Compares actual punches against employee scheduled shifts (e.g., Standard 9-5, 4x10, Night Shifts).
  - Flags absent days unless covered by approved PTO, Sick Leave, or Official Company Holidays.
  - Flags early departures, late clock-ins, and unscheduled shifts.
- **Overtime & Labor Law Calculation**:
  - Daily overtime: >8 hours in a workday (1.5x regular rate).
  - Daily double time: >12 hours in a workday (2.0x regular rate) where applicable.
  - Weekly overtime: >40 non-overtime hours in a workweek.
  - 7th consecutive day overtime rules (FLSA / California labor standards).
- **Rounding Rules**: Configurable punch rounding (exact minute, 5-minute, 6-minute [tenth of an hour], 15-minute 7/8 rule).
- **Meal & Rest Break Compliance**: Flags shifts >5 hours without minimum 30-minute meal break.

### 3.2 Cognitive LLM Layer (Judgment & Communication)
- **Ambiguous Note Disambiguation**: Parses unstructured explanations (e.g., *"Badge reader died at 8:45, worked until 5:30 with Sarah on staging rollback"*). Extracts candidate punch times, assigns confidence score (0.00–1.00), and provides evidence rationale.
- **Context-Aware Reminder Drafting**: Generates professional, polite, and personalized employee reminders based on specific missing entry types and remaining time before pay period cut-off.
- **Manager Escalation Recommendations**: Evaluates employee responsiveness to previous reminders; recommends escalation to manager when deadlines loom or repeated non-compliance is detected.
- **Period Exception Executive Summaries**: Summarizes complex multi-employee exceptions into high-level executive briefs highlighting top risk areas, overtime spikes, and pending approvals.
- **CLAUDE_KEY Integration**: Communicates via `claude -p` CLI with mock fallback when key is not present.

### 3.3 Human Approval Gate (HITL)
- **Explicit Period Close Sign-Off**: Prevents payroll export generation while unresolved critical exceptions remain.
- **Interactive Review Interface**: CLI / Web UI review workflow presenting flagged exceptions, system-suggested fixes, and auditor notes.
- **Action Set**: `APPROVE`, `MODIFY_AND_APPROVE`, `REJECT`, `OVERRIDE_WITH_REASON`.
- **Sign-Off Metadata**: Records approver identity, IP/session, timestamp, and digital authorization token.

### 3.4 Tamper-Evident Audit Ledger
- **Append-Only Event Sourcing**: Every state mutation is logged as an immutable event.
- **Event Types**:
  - `TIMECARD_INGESTED`
  - `RULE_VIOLATION_FLAGGED`
  - `LLM_DISAMBIGUATION_PROPOSED`
  - `REMINDER_SENT`
  - `ESCALATION_TRIGGERED`
  - `PUNCH_MANUALLY_ADJUSTED`
  - `EXCEPTION_RESOLVED`
  - `PAYROLL_APPROVED`
  - `PAYROLL_EXPORTED`
- **Hash Chaining**: Each audit entry contains a cryptographic SHA-256 hash chaining to the preceding entry, preventing retroactive record tampering.

### 3.5 Payroll Export Generation
- **Supported Formats**:
  - Standardized Payroll CSV (compatible with Gusto, ADP Workforce Now, Paychex).
  - Structured Payroll JSON (API-ready).
  - Period Summary Markdown Report.
- **Fields**: Employee ID, Full Name, Department, Pay Period Start/End, Regular Hours, Overtime Hours, Double-Time Hours, Holiday Hours, PTO Hours, Gross Total Hours, Exception Count, Approver Signature.

---

## 4. Guardrails & Safety Constraints

1. **Arithmetic Immutability**: LLMs must never compute sums, products, differences, or round hours. All numerical calculations are strictly executed in Python standard library (`decimal.Decimal` or `datetime.timedelta`).
2. **Zero Auto-Write on Ground Truth**: LLM inferences are categorized as `PROPOSALS`. They can never directly overwrite timecard database records without explicit rules verification or human confirmation.
3. **Privacy & PII Protection**: Employee PII (Social Security Numbers, hourly wage rates, personal phone numbers) is stripped or masked prior to sending prompts to the LLM.
4. **Execution Safety**: Evaluator commands in `run.yaml` must execute non-interactively, deterministically, and idempotently across Linux and Windows environments.

---

## 5. Non-Functional Requirements

- **Platform Compatibility**: Cross-platform (Windows PowerShell / Linux Bash), Python 3.10+.
- **Performance**: Ingestion and validation of 1,000 timecards in <1.0 second.
- **Zero Third-Party Database Dependency**: Self-contained SQLite / file-based JSON storage for zero-friction setup and grading.
- **Comprehensive Test Coverage**: Unit tests for all rule validations, overtime rules, LLM prompt generation, audit hash integrity, and payroll export formats.
