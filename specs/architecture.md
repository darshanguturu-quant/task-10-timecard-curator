# System Architecture Specification
## Task 10: Timecard Curator — Hybrid Rules Engine + LLM Judgment

---

## 1. High-Level Architectural Diagram

```mermaid
flowchart TD
    subgraph INGESTION ["1. Ingestion & Normalization Layer"]
        RawFiles["Raw Timecards (CSV / JSON)"] --> Parser["Timecard Ingestion Parser"]
        CalendarData["Holiday, Shift & Leave Schedules"] --> CalendarEngine["Schedule/Calendar Registry"]
    end

    subgraph DETERMINISTIC ["2. Deterministic Rules Engine (Zero LLM Math)"]
        Parser --> StateValidator["Punch State Machine & Sequence Validator"]
        CalendarEngine --> StateValidator
        StateValidator -->|Unmatched / Missing Punches| ExceptionTriage["Exception Registry & Flagging"]
        StateValidator -->|Valid Punch Intervals| HourCalc["FLSA / Labor Code Overtime & Hours Calculator"]
        HourCalc --> Totals["Regular, OT, DT, Holiday, PTO Totals (Decimal Math)"]
    end

    subgraph COGNITIVE ["3. Cognitive LLM Layer (claude -p / Fallback)"]
        ExceptionTriage -->|Ambiguous Notes / Punches| Disambiguator["LLM Disambiguation Agent"]
        ExceptionTriage -->|Missing Punch Deadlines| ReminderAgent["Context-Aware Reminder Drafter"]
        ExceptionTriage -->|Repeated Unacknowledged| EscalationAgent["Manager Escalation Agent"]
        Totals & ExceptionTriage --> Summarizer["Executive Anomaly & Period Summarizer"]
    end

    subgraph AUDIT ["4. Tamper-Evident Cryptographic Ledger"]
        AuditEngine["Append-Only Event Ledger (SHA-256 Chaining)"]
        StateValidator -.->|Log Flag| AuditEngine
        Disambiguator -.->|Log Proposal| AuditEngine
        ReminderAgent -.->|Log Reminder| AuditEngine
        EscalationAgent -.->|Log Escalation| AuditEngine
    end

    subgraph HITL ["5. Human Approval Gateway (HITL Gate)"]
        Summarizer --> ReviewUI["Manager / Payroll Review Interface (CLI / Dashboard)"]
        Disambiguator --> ReviewUI
        ReviewUI -->|Review Proposals & Approve| ApprovalDecision{"Human Sign-off?"}
        ApprovalDecision -->|Modifications / Waivers| CorrectionEngine["Manual Adjustment Handler"]
        CorrectionEngine --> StateValidator
        CorrectionEngine -.->|Log Manual Edit| AuditEngine
        ApprovalDecision -->|Formal Approval Signature| ApprovalToken["Digital Sign-Off Record"]
        ApprovalToken -.->|Log Approval| AuditEngine
    end

    subgraph EXPORT ["6. Payroll Export & Reporting Engine"]
        ApprovalToken --> ExportGate{"Gate Check: All Exceptions Resolved & Signed?"}
        ExportGate -->|Passed| Exporters["Payroll Export Serializers"]
        ExportGate -->|Blocked| BlockAlert["Export Blocked: Unresolved Exceptions"]
        Exporters --> Gusto["Gusto Compatible CSV"]
        Exporters --> ADP["ADP Workforce Now CSV"]
        Exporters --> JSON["API-Ready Payroll JSON"]
        Exporters --> MarkdownReport["Pay Period Summary MD"]
        Exporters -.->|Log Export Event| AuditEngine
    end
```

---

## 2. Component Specifications

### 2.1 Ingestion & Normalization Layer
- **Responsibility**: Ingests, parses, and standardizes multi-source punch logs (mobile apps, badge readers, web clocks).
- **Punch Normalization**:
  - Validates ISO-8601 timestamps and forces conversion to standard UTC or employee timezone.
  - Standardizes punch types into canonical enum: `CLOCK_IN`, `CLOCK_OUT`, `BREAK_START`, `BREAK_END`.
  - Normalizes optional metadata: `project_code`, `department`, `device_id`, `gps_location`, `notes`.

### 2.2 Deterministic Rules Engine (The Ironclad Mathematical Core)
The rules engine executes **100% deterministic logic** using pure Python functions and `decimal.Decimal` calculations.
1. **Sequence Validator (Finite State Machine)**:
   - Valid state transitions:
     - `OUT` -> `CLOCK_IN` -> `WORKING`
     - `WORKING` -> `BREAK_START` -> `ON_BREAK`
     - `ON_BREAK` -> `BREAK_END` -> `WORKING`
     - `WORKING` -> `CLOCK_OUT` -> `OUT`
   - Any violation (e.g., `CLOCK_IN` while `WORKING`, or punch at end of day without `CLOCK_IN`) generates a deterministic `TimecardException` with an exact error code (`E101_UNMATCHED_CLOCK_IN`, `E102_MISSING_CLOCK_OUT`, `E103_INVALID_SEQUENCE`, `E104_NEGATIVE_DURATION`).
2. **Schedule & Shift Matcher**:
   - Compares timesheet dates against employee roster schedules.
   - Detects scheduled workdays with zero punches (`E201_ABSENT_UNLOGGED`).
   - Checks whether absence overlaps with company holidays (`H_HOLIDAY`) or approved leave (`L_PTO`, `L_SICK`). If covered, auto-credits statutory hours. If not covered, flags as unapproved absence.
   - Flags unscheduled shifts (`E202_UNSCHEDULED_SHIFT`), excessive tardiness (`E203_LATE_ARRIVAL`), and unapproved early departures (`E204_EARLY_DEPARTURE`).
3. **FLSA Overtime Calculator**:
   - Calculates daily regular hours up to 8.0 hours.
   - Calculates daily overtime hours between 8.0 and 12.0 hours (1.5x).
   - Calculates daily double-time hours exceeding 12.0 hours (2.0x).
   - Tracks weekly cumulative regular hours: any hours over 40.0 regular hours in a single workweek become weekly overtime.
   - Evaluates California 7th consecutive day rule: first 8 hours on 7th day are overtime (1.5x), hours past 8 are double-time (2.0x).
4. **Rounding Engine**:
   - Supports configurable 7/8 minute rounding rule (Quarter-hour FLSA compliant):
     - 1–7 minutes rounds down to previous 15-minute mark.
     - 8–14 minutes rounds up to next 15-minute mark.
   - Also supports exact-minute calculations.

### 2.3 Cognitive LLM Layer (The Disambiguation & Communication Specialist)
The LLM layer is strictly decoupled from numerical computation. It handles unstructured text interpretation and communication:
1. **Ambiguous Note Disambiguator**:
   - Prompt input: Employee's partial punch, expected shift, and raw note text (e.g., *"badge failed when I got here at 9:05am, stayed till 6:15pm with Dave fixing server"*).
   - LLM task: Extract candidate punch times (`suggested_clock_in: 09:05`, `suggested_clock_out: 18:15`), confidence score, and clear reasoning.
   - Safe execution: LLM outputs strict JSON. Proposals are attached to the exception record as a `CandidateFix` and presented to the manager; they **never** auto-overwrite timesheet data without approval.
2. **Context-Aware Reminder Drafter**:
   - Evaluates missing punches, deadline urgency, and employee name.
   - Drafts polite, clear, and actionable Slack/email reminders detailing the exact missing punch date and instructions on how to resolve.
3. **Manager Escalation Agent**:
   - When an employee has unacknowledged reminders within 12–24 hours of pay period close, this agent drafts an escalation alert to the direct manager with impact summary.
4. **Executive Anomaly Summarizer**:
   - Consolidates total hours, overtime trends, exception counts, and top policy deviations into a 2-paragraph executive brief for the payroll approver.

### 2.4 Cryptographic Audit Ledger
- To guarantee tamper-evident compliance for labor audits, every single event is logged sequentially with SHA-256 hash chaining:
  $$\text{Hash}_n = \text{SHA256}(\text{Hash}_{n-1} + \text{Timestamp} + \text{EventType} + \text{Actor} + \text{PayloadJSON})$$
- Verification utility scans the ledger from Genesis block to latest entry, confirming zero tampering.

### 2.5 Human Approval Gateway (HITL)
- State machine for pay period:
  `INGESTED` $\rightarrow$ `RULES_CHECKED` $\rightarrow$ `EXCEPTIONS_PENDING` $\rightarrow$ `UNDER_REVIEW` $\rightarrow$ `APPROVED` $\rightarrow$ `EXPORTED`
- Export is physically blocked until `status == APPROVED` and `unresolved_critical_exceptions == 0`.
- An approver can:
  - `Accept Proposal`: Accepts LLM or heuristic suggested punch fix.
  - `Manual Edit`: Overrides punch with explicit reason.
  - `Waive Exception`: Dismisses a benign warning with logged rationale.
  - `Batch Approve`: Approves all clean and resolved timesheets with a digital signature token.

### 2.6 Payroll Export Engine
- Formats:
  - **Gusto CSV**: `Employee ID, First Name, Last Name, Regular Hours, Overtime Hours, Double Time Hours, PTO Hours, Holiday Hours`.
  - **ADP Workforce Now CSV**: Standard ADP batch format with company code, file number, earnings codes (`REG`, `OT`, `DT`, `PTO`, `HOL`).
  - **JSON Export**: Rich, hierarchical JSON containing pay period metadata, employee breakdown, audit signature, and export hash.
  - **Pay Period Summary Report**: Human-readable Markdown summary with tabular totals and signed audit certificate.
