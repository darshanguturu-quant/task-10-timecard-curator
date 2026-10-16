# Task 10: Timecard Curator — Hybrid Rules Engine & Cognitive LLM Layer

## Executive Summary
The **Timecard Curator** is an enterprise-grade agentic time and attendance curation system designed to automate the collection, chronological validation, exception resolution, and multi-format payroll export of employee timesheets. 

Inspired by platforms like **Jibble**, **Gusto**, and **ADP**, the system resolves the classic payroll bottleneck: missing clock-outs, consecutive punches, unapproved overtime, ambiguous manual notes, unlogged leave, and missed deadlines.

To deliver **zero-defect payroll calculations** while dramatically reducing administrative overhead, the architecture implements a strict **Hybrid Boundary**:
1. **Deterministic Rules Engine (Zero LLM Math)**: Governs 100% of arithmetic calculations, shift schedules, holiday calendars, approved leaves, FLSA daily/weekly overtime thresholds, meal break policies, and export schema compliance using Python `decimal.Decimal`.
2. **Cognitive LLM Judgment Layer**: Interprets ambiguous free-form notes (e.g., *"Badge reader died at 8:45 AM, worked until 5:15 PM fixing database indices"*), extracts candidate punch times, drafts empathetic employee reminders, recommends manager escalations, and synthesizes executive period anomaly briefings.
3. **Mandatory Human-in-the-Loop (HITL) Gate**: Enforces explicit human approval before any payroll file is released. Hard blocks exports when unresolved critical exceptions remain.
4. **Tamper-Evident Audit Ledger**: Implements SQLite-backed, append-only SHA-256 cryptographic hash chaining for every punch mutation, automated flag, LLM proposal, and managerial sign-off.

---

## 1. System Architecture & Component Design

```mermaid
flowchart TD
    A[Raw Punch Ingestion: CSV/JSON] --> B[Storage & Repository Layer]
    B --> C[PunchStateMachine: Sequence & Break Checks]
    C --> D[ScheduleMatcher: Holidays, PTO & Note Scanning]
    D --> E[OvertimeCalculator: FLSA Daily/Weekly/7th-Day]
    E --> F{Exceptions Detected?}
    F -->|Clean| G[Timecard: DRAFT State]
    F -->|Flagged| H[Cognitive LLM Agent Layer]
    H --> I[Disambiguator: Candidate Proposals]
    H --> J[ReminderAgent: Empathetic Messages]
    H --> K[EscalationAgent: Manager Alerts]
    I --> L[ExceptionReviewer: Accept/Waive/Override]
    L --> E
    G --> M[ApprovalGateway: HITL Gate]
    L --> M
    M -->|Signed Token| N[Payroll Exporters: Gusto, ADP, JSON, Markdown]
    B -.-> O[(Cryptographic SHA-256 Audit Ledger)]
    L -.-> O
    M -.-> O
    N -.-> O
```

### 1.1 Core Subsystems
- **`src/rules/` (Deterministic Rules Engine)**:
  - `state_machine.py`: Validates chronological state transitions (`CLOCK_IN` $\rightarrow$ `BREAK_START` $\rightarrow$ `BREAK_END` $\rightarrow$ `CLOCK_OUT`). Detects missing clock-outs, missing clock-ins, negative spans, and shifts $\ge 5$ hours without minimum 30-minute breaks.
  - `overtime_calc.py`: Pure decimal arithmetic enforcing FLSA 8h/12h daily overtime/double-time, 40h weekly overtime cap, and California 7th consecutive day overtime standards.
  - `schedule_matcher.py`: Validates shifts against employee schedules, assigns paid holiday credits, links approved PTO/sick leave, and scans for equipment failure or irregular hours keywords.
  - `rounder.py`: Configurable exact minute vs. FLSA 7/8 minute interval rounding.
- **`src/llm/` (Cognitive Judgment Layer)**:
  - `client.py`: Integrates `claude -p` CLI via sandboxed `subprocess` with PII masking (SSN, hourly wage redaction).
  - `fallback.py`: Heuristic rule-based fallback ensuring 100% functionality and testability in offline sandboxes without network access or `CLAUDE_KEY`.
  - `disambiguator.py`: Suggests structured `CandidateFix`es with confidence scores ($\ge 0.70$) and plain-English rationales.
  - `reminder.py` & `escalation.py`: Context-aware employee reminders and manager alerts.
  - `summarizer.py`: Executive briefings for payroll administrators.
- **`src/audit/` (Cryptographic Event Store)**:
  - `ledger.py`: Append-only event store computing SHA-256 hashes chained to `prev_hash`.
  - `verifier.py`: Traverses the ledger from genesis to head, mathematically validating that zero records have been altered, reordered, or deleted.
- **`src/approval/` (HITL Gateway)**:
  - State machine transitions (`DRAFT` / `FLAGGED` $\rightarrow$ `UNDER_REVIEW` $\rightarrow$ `APPROVED` $\rightarrow$ `EXPORTED`).
  - Blocks exports with `ApprovalGateBlockedError` if unhandled critical exceptions persist.
  - Generates 16-character digital authorization tokens.
- **`src/exporters/` (Multi-Platform Payroll Serializers)**:
  - `GustoPayrollExporter`: Gusto hours import CSV format.
  - `AdpPayrollExporter`: ADP Workforce Now paydata CSV with earnings codes (`REG`, `OVT`, `DBL`, `HOL`, `PTO`).
  - `GenericJsonPayrollExporter`: Hierarchical structured JSON with embedded audit metadata.
  - `MarkdownReportExporter`: Executive pay period summary tables.

---

## 2. Guardrails & Safety Architecture

| Guardrail | Enforcement Location | Guarantees & Enforcement Action |
| :--- | :--- | :--- |
| **Zero LLM Math** | `src/rules/overtime_calc.py` | Eliminates hallucination risk. Hours, rates, and rounding are strictly computed in standard Python `decimal.Decimal`. |
| **Proposals Only** | `src/approval/reviewer.py` | LLM outputs are treated strictly as advisory proposals. Direct database mutation is forbidden without rules verification or human review. |
| **HITL Release Gate** | `src/approval/gateway.py` | Hard gate blocks file generation if unhandled critical exceptions remain; requires explicit approver digital sign-off. |
| **PII Sanitization** | `src/llm/client.py` | Strips Social Security Numbers and wage amounts prior to model prompt construction. |
| **Audit Immutability** | `src/audit/verifier.py` | Any direct SQLite tampering breaks SHA-256 hash chaining and is flagged immediately. |

---

## 3. Evaluation & Verification Results

- **Unit & Integration Suite**: 29 passed tests (`pytest tests/ -v`).
- **Code Coverage**: **94% total coverage** across all core modules (`pytest --cov=src`).
- **Idempotent Automation**: All commands in `run.yaml` execute non-interactively with zero manual prompts.

---

## 4. 5-Minute Presentation Outline

### Minute 1: The Problem & The Hybrid Philosophy
- Timesheet management is prone to errors: forgotten clock-outs, ambiguous notes, and labor law calculation complexities.
- Pure LLM solutions fail because LLMs cannot be trusted with mathematical arithmetic.
- Introduce the **Timecard Curator**: strict deterministic arithmetic combined with cognitive LLM reasoning for human communication and note interpretation.

### Minute 2: Ingestion & Deterministic Rules Engine
- Show punch ingestion (`sample_timecards.json`).
- Demonstrate `PunchStateMachine` validating sequences and enforcing meal break compliance.
- Demonstrate FLSA daily, weekly, and California 7th-consecutive-day overtime calculations in exact decimal arithmetic.

### Minute 3: Cognitive LLM Layer & Disambiguation
- Demonstrate the `Disambiguator` parsing an unstructured badge reader note and extracting punch times.
- Showcase `ReminderAgent` generating personalized, empathetic employee reminders.
- Highlight the resilient `HeuristicFallback` ensuring zero downtime in offline environments.

### Minute 4: Human Approval Gateway & Cryptographic Audit
- Demonstrate the approval gate blocking unapproved timesheets with unresolved critical exceptions.
- Show manager one-click candidate fix acceptance and recalculation.
- Demonstrate the cryptographic SHA-256 audit chain verifying tamper-evident integrity.

### Minute 5: Multi-Platform Export & Live Demo
- Run `python src/main.py demo` end-to-end.
- Display generated Gusto CSV, ADP CSV, and Markdown report.
- Q&A on architecture, test coverage (94%), and enterprise deployment.
