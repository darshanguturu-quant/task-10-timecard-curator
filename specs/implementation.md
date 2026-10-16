# Implementation Plan & Technical Decisions
## Task 10: Timecard Curator — Hybrid Rules Engine + LLM Judgment

---

## 1. Directory Structure Layout

The complete codebase will be organized within `task-10-timecard-curator/` following clean architecture principles:

```
task-10-timecard-curator/
├── .gitignore                    # Python/cache/db ignores
├── README.md                     # Repository overview & quick start
├── run.yaml                      # AIntropy evaluation configuration
├── requirements.txt              # Production & test dependencies
├── specs/                        # Task 10 Specifications (Isolated)
│   ├── prd.md                    # Product requirements document
│   ├── tech-stack.md             # Technology choices & dependencies
│   ├── architecture.md           # System architecture & dataflow
│   ├── rules.md                  # Development rules & constraints
│   ├── implementation.md         # This implementation blueprint
│   └── progress.md               # Milestones & progress tracker
├── data/                         # Sample datasets & fixtures
│   ├── sample_employees.json     # Employee roster & schedules
│   ├── sample_holidays.json      # Company holiday calendar
│   ├── sample_leaves.json        # Approved leave/PTO records
│   └── sample_timecards.json     # Varied timesheets (clean, missing, ambiguous)
├── src/                          # Application source code
│   ├── __init__.py
│   ├── main.py                   # Main CLI entrypoint
│   ├── config.py                 # System configuration & environment flags
│   ├── models/                   # Pydantic domain models
│   │   ├── __init__.py
│   │   ├── employee.py           # Employee, schedule, holiday, leave schemas
│   │   ├── punch.py              # Punch types, raw events, punch sequences
│   │   ├── timecard.py           # Timesheet headers, days, calculated hours
│   │   ├── exception.py          # Anomaly codes, candidate fixes, severity
│   │   └── audit.py              # Audit event models & hash structures
│   ├── rules/                    # Deterministic Rules Engine (Zero LLM Math)
│   │   ├── __init__.py
│   │   ├── state_machine.py      # Punch sequence validator (IN/OUT/BREAK)
│   │   ├── schedule_matcher.py   # Shift alignment, absences, holidays, leave
│   │   ├── overtime_calc.py      # FLSA daily (8h/12h), weekly (40h), 7th-day
│   │   ├── rounder.py            # 7/8 minute FLSA rounding & exact modes
│   │   └── engine.py             # Main deterministic evaluation coordinator
│   ├── llm/                      # Cognitive LLM Judgment Layer
│   │   ├── __init__.py
│   │   ├── client.py             # Subprocess adapter for `claude -p`
│   │   ├── fallback.py           # Heuristic rule-based fallback engine
│   │   ├── disambiguator.py      # Natural language note parser & punch suggester
│   │   ├── reminder.py           # Context-aware employee reminder drafter
│   │   ├── escalation.py         # Manager escalation advisor
│   │   └── summarizer.py         # Pay period executive anomaly summarizer
│   ├── audit/                    # Cryptographic Audit Ledger
│   │   ├── __init__.py
│   │   ├── ledger.py             # Append-only SHA-256 hash-chained event store
│   │   └── verifier.py           # Ledger integrity & tamper verification
│   ├── approval/                 # Human-in-the-Loop Gateway
│   │   ├── __init__.py
│   │   ├── gateway.py            # Approval state machine & sign-off tokens
│   │   └── reviewer.py           # Interactive & programmatic exception triage
│   ├── exporters/                # Payroll Export Serializers
│   │   ├── __init__.py
│   │   ├── base.py               # Abstract export serializer interface
│   │   ├── gusto.py              # Gusto payroll CSV exporter
│   │   ├── adp.py                # ADP Workforce Now CSV exporter
│   │   ├── generic_json.py       # API-ready hierarchical JSON exporter
│   │   └── report_md.py          # Markdown executive summary report
│   └── storage/                  # SQLite Repository
│       ├── __init__.py
│       ├── db.py                 # SQLite connection manager & migrations
│       └── repository.py         # Timecard, employee, and audit CRUD
├── tests/                        # Comprehensive Pytest Suite
│   ├── __init__.py
│   ├── conftest.py               # Fixtures & sample datasets
│   ├── test_rules_engine.py      # Overtime math, sequences, breaks, holidays
│   ├── test_llm_layer.py         # Disambiguation, reminders, mock/fallback
│   ├── test_audit_ledger.py      # SHA-256 chaining, tamper detection
│   ├── test_approval_gate.py     # State transitions & export blocking
│   ├── test_exporters.py         # Gusto/ADP/JSON formatting validation
│   └── test_cli_e2e.py           # End-to-end non-interactive pipeline test
└── docs/                         # Submission Documentation
    └── README.md                 # 2-page writeup & slide-ready overview
```

---

## 2. Phase-by-Phase Development Plan

### Phase 1: Environment Setup & Domain Modeling
- Create `requirements.txt` with pinned dependencies (`pydantic`, `rich`, `click`, `jinja2`, `pytest`).
- Implement Pydantic data schemas for Employees, Schedules, Punches, Exceptions, Audit Events, and Calculated Timesheets.
- Prepare realistic test fixture data (`sample_employees.json`, `sample_holidays.json`, `sample_leaves.json`, `sample_timecards.json`) covering:
  - Clean regular shifts.
  - Missed clock-outs.
  - Ambiguous human notes (e.g., *"badge reader broke, left around 5:15"*).
  - Daily and weekly overtime + California 7th-day edge cases.
  - Holidays and approved PTO integration.

### Phase 2: Deterministic Rules Engine (Zero LLM Math)
- Build the `PunchStateMachine` to validate punch chronology and detect unclosed or illegal punch sequences.
- Implement `ScheduleMatcher` to align shifts, identify missing days, and cross-reference company holidays and approved leaves.
- Implement `OvertimeCalculator` with exact `decimal.Decimal` arithmetic enforcing FLSA 8h/12h daily overtime/double-time and 40h weekly overtime.
- Implement FLSA 7/8 minute rounding rules.
- Write unit tests verifying 100% mathematical precision across all labor rule variations.

### Phase 3: Cryptographic Audit Ledger
- Build SQLite-backed event store `AuditLedger`.
- Implement SHA-256 hash chaining: every record includes `prev_hash` and generates `curr_hash`.
- Build `AuditVerifier` to detect any manual row modification or tampering.
- Unit test ledger integrity and tamper alerts.

### Phase 4: Cognitive LLM Layer (`claude -p` & Fallback)
- Implement `ClaudeCliClient` invoking `claude -p` via sandboxed `subprocess`.
- Implement resilient `HeuristicFallback` for offline grading sandboxes without `CLAUDE_KEY`.
- Implement `Disambiguator` returning structured candidate punch proposals with confidence scores and reasoning.
- Implement `ReminderAgent` drafting context-aware employee messages.
- Implement `EscalationAgent` flagging urgent unacknowledged exceptions to managers.
- Implement `ExecutiveSummarizer` generating concise anomaly briefs.

### Phase 5: Human Approval Gateway (HITL Gate)
- Implement approval workflow state machine (`DRAFT` $\rightarrow$ `FLAGGED` $\rightarrow$ `UNDER_REVIEW` $\rightarrow$ `APPROVED` $\rightarrow$ `EXPORTED`).
- Enforce hard export blocking if unhandled exceptions exist.
- Build interactive and programmatic exception resolution (accept proposal, manual override with reason, waive).

### Phase 6: Payroll Exporters
- Implement Gusto CSV exporter matching official Gusto hours import specification.
- Implement ADP Workforce Now CSV exporter with standard earnings codes (`REG`, `OT`, `DT`, `PTO`, `HOL`).
- Implement JSON exporter with embedded audit hash verification.
- Implement Markdown pay period summary report.

### Phase 7: CLI Interface & `run.yaml` Integration
- Build intuitive `src/main.py` CLI with rich subcommands:
  - `python src/main.py ingest --input data/sample_timecards.json`
  - `python src/main.py curate --auto-suggest`
  - `python src/main.py review --non-interactive --auto-approve`
  - `python src/main.py export --format all --output exports/`
  - `python src/main.py audit-verify`
- Update `run.yaml` with exact, idempotent setup, run, and test commands.

### Phase 8: Comprehensive Testing, Documentation & 2-Page Writeup
- Run complete test suite (`pytest tests/`) validating all workflows.
- Author `docs/README.md` containing the complete 2-page write-up, architecture diagrams, evaluation metrics, and 5-minute presentation guide.
