# Technology Stack & System Architecture Specifications
## Task 10: Timecard Curator — Hybrid Rules Engine + LLM Judgment

---

## 1. Core Architecture & Language

- **Primary Language**: Python 3.10+
  - *Rationale*: Universal support across test runners, standard library math (`decimal.Decimal`), robust date/time handling (`datetime`, `zoneinfo`), and native compatibility with AIntropy evaluation environments.
- **Architectural Style**: Clean Modular Architecture with Layered Separation of Concerns:
  1. **Domain Layer**: Core timecard entities, punch events, work schedules, holiday/leave models, and exception definitions.
  2. **Deterministic Rules Engine**: Pure, side-effect-free validation and calculation functions.
  3. **Cognitive Agent Layer**: LLM client adapter for natural language disambiguation, reminder generation, and executive summaries.
  4. **Persistence & Audit Layer**: Event-sourced SQLite database with cryptographic SHA-256 hash chaining.
  5. **Human Approval Gateway**: HITL state machine managing approval gates and exceptions waivers.
  6. **Export & Delivery Layer**: Formatters for Gusto/ADP/QuickBooks CSV and JSON payroll standards.
  7. **CLI & Automation Layer**: User-friendly, scriptable CLI with Rich terminal formatting.

---

## 2. Dependencies & Libraries

### 2.1 Core Runtime Dependencies (`requirements.txt`)
| Library | Version | Purpose & Rationale |
| :--- | :--- | :--- |
| **pydantic** | `>=2.5.0` | Strict schema validation, data parsing, serialization, and type safety for timecards, audit events, and payroll exports. |
| **rich** | `>=13.7.0` | High-impact terminal UI: formatted exception tables, progress bars, diff views, and visual approval prompts. |
| **click** | `>=8.1.0` | Ergonomic command-line interface framework for all curator commands (`ingest`, `validate`, `review`, `approve`, `export`, `audit`). |
| **jinja2** | `>=3.1.2` | Clean templating for payroll export formats, executive summary markdown, and LLM prompt rendering. |
| **tabulate** | `>=0.9.0` | Plain-text table rendering for export reports and automated grader output. |

### 2.2 Standard Library Components (Zero External Overhead)
- **`decimal`**: Precise financial and fractional hour calculations (avoids floating point drift).
- **`datetime` / `zoneinfo`**: Timezone-aware timestamp arithmetic, shift boundary matching, and holiday calculation.
- **`sqlite3`**: Zero-configuration, file-backed local database for timesheets, employee directories, and audit logs.
- **`hashlib`**: SHA-256 cryptographic hashing for tamper-evident audit ledger chaining.
- **`subprocess`**: Safe, sandboxed invocation of `claude -p` for LLM judgment tasks.
- **`json` / `csv`**: High-performance data interchange and payroll file generation.

### 2.3 Testing & Quality Assurance
| Library | Version | Purpose |
| :--- | :--- | :--- |
| **pytest** | `>=8.0.0` | Test runner for deterministic rule tests, overtime math, audit ledger verification, and workflow integration tests. |
| **pytest-mock** | `>=3.12.0` | Mocking LLM subprocess calls and date/time anchors for timecard replay. |

---

## 3. LLM Integration Architecture: `claude -p` & Fallback

The assignment guidelines specify:
> *"Assume `CLAUDE_KEY` is usable through `claude -p`; it is not an Anthropic API key."*

### Subprocess Invocation Adapter
```
[LLM Agent Layer]
        │
        ▼
[ClaudeCliClient]
        │
        ├─► Is `claude` executable in PATH?
        │      ├─ YES: Execute `claude -p "<prompt>"` with timeout (15s) and captured stdout.
        │      └─ NO:  Fallback to Deterministic Mock/Heuristic Engine
        │
        ├─► Output Validation:
        │      Parse structured JSON output from model response.
        │      If invalid JSON, retry with extraction regex or fallback.
```

### Heuristic / Mock Fallback Engine
To ensure complete testability and 100% pass rates in environments without the `claude` CLI or network access (such as automated CI sandboxes), the system contains a built-in **Rule-Based Heuristic Fallback Engine**:
- Matches common phrase patterns in ambiguous notes (e.g., regex extraction for times like `"5:15 PM"`, `"left at 5:30"`, `"badge issue"`).
- Produces valid, structured fix recommendations matching the LLM schema.
- Provides fallback reminder templates and exception summaries.

---

## 4. Storage & Persistence Schema

### SQLite Database (`timecard_curator.db`)
1. **`employees`**: Employee ID, name, email, department, manager ID, hourly wage, schedule template ID, timezone.
2. **`schedules`**: Shift templates (start time, end time, scheduled days, lunch duration).
3. **`holidays`**: Official company calendar holidays and observed dates.
4. **`leaves`**: Approved PTO, sick leave, jury duty, bereavement records.
5. **`timecards`**: Timecard headers per employee and pay period (status: `DRAFT`, `FLAGGED`, `APPROVED`, `EXPORTED`).
6. **`punches`**: Individual punch events (ID, timecard ID, timestamp, punch type, project, notes, source).
7. **`exceptions`**: Detected anomalies (ID, timecard ID, punch ID, exception code, severity, details, suggested fix, status: `OPEN`, `RESOLVED`, `WAIVED`).
8. **`audit_events`**: Append-only ledger with cryptographic hash chaining:
   - `event_id` (UUID)
   - `prev_hash` (SHA-256 of previous row)
   - `timestamp` (UTC ISO-8601)
   - `event_type` (`TIMECARD_PUNCH`, `EXCEPTION_FLAGGED`, `LLM_PROPOSAL`, `REMINDER_SENT`, `MANUAL_CORRECTION`, `APPROVAL_GRANTED`, `PAYROLL_EXPORTED`)
   - `actor` (`SYSTEM`, `LLM_AGENT`, `MANAGER:id`, `ADMIN:id`)
   - `payload_json` (Full before/after state diff or event data)
   - `curr_hash` (SHA-256 of `prev_hash + timestamp + event_type + actor + payload_json`)

---

## 5. Security & Isolation Strategy

1. **Parallel Task Isolation**: All dependencies, virtual environment (`.venv`), database files, and caches reside strictly in `task-10-timecard-curator/`. Sibling folders like Task 9 or parent files are never accessed or mutated.
2. **PII Redaction**: When dispatching prompts to `claude -p`, employee names and IDs are anonymized with temporary session aliases (e.g., `Employee_A3F`), and wage/salary data is strictly excluded.
3. **Non-Interactive Execution**: All CLI subcommands provide a `--non-interactive` or `--auto-approve` flag to enable headless end-to-end execution in `run.yaml`.
