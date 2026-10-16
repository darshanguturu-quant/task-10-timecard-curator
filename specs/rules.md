# Project Development Rules & Constraints
## Task 10: Timecard Curator — Hybrid Rules Engine + LLM Judgment

---

## 1. Cardinal Architectural Constraints

### Rule 1: Zero LLM Math & Final Validation
- Under **NO** circumstances should an LLM model or prompt be invoked to compute arithmetic sums, subtractions, overtime hours, wage totals, rounding, or pay period balances.
- All calculations must be computed using standard Python decimal arithmetic (`decimal.Decimal`) and `datetime.timedelta`.
- Final validation of any timesheet, proposed correction, or payroll file must be performed exclusively by the deterministic rules engine.

### Rule 2: Proposals Only — No Direct LLM Mutations
- LLM outputs are strictly treated as **Advisory Proposals** (`CandidateFix`).
- The LLM can never directly mutate timecards, punch logs, or database rows.
- Every proposed punch change or schedule fix requires validation by the rules engine and explicit authorization by a human reviewer (or an authorized automated policy threshold with full audit logging).

### Rule 3: Mandatory Human Approval Gate for Payroll Releases
- No payroll export (CSV, JSON, or downstream webhook) may be produced or marked as final without an explicit human sign-off (`APPROVED` state).
- The export engine must enforce a hard gate check: if any unhandled or unwaived critical exceptions remain in the pay period, export generation will fail fast with an explanatory exit code and report.

### Rule 4: Cryptographic, Append-Only Audit Integrity
- Every event affecting timesheet state—raw punch ingestion, rule violation flags, LLM prompt suggestions, reminder dispatches, manual edits, approvals, and exports—must be logged in the audit ledger.
- Each audit entry must calculate a SHA-256 hash chaining to the preceding entry. Modifying, deleting, or reordering audit entries will invalidate the ledger chain.

### Rule 5: Strict PII Sanitization & Confidentiality
- Prompts sent to external models (via `claude -p` or mock engines) must strip or mask sensitive employee identifiers.
- Social Security Numbers, bank account routing details, home addresses, and hourly pay rates must never be embedded in LLM prompts. Use anonymized tokens (e.g., `Employee_Ref_01`).

---

## 2. Parallel Task Isolation & Clean Coding Rules

### Rule 6: Absolute Isolation from Parallel Tasks (e.g., Task 9)
- All code, dependencies, virtual environments, data files, configurations, and documentation for Task 10 must remain strictly within `task-10-timecard-curator/`.
- Never modify, import from, overwrite, or delete any files in parent directories or parallel task folders (such as Task 9's files in `specs/` or `src/`).
- Task 10 must be self-contained and run cleanly from a fresh checkout of its own repository.

### Rule 7: Zero External Database Overhead
- Do not require PostgreSQL, MySQL, Redis, or external message queues.
- Use SQLite (`sqlite3`) and local file storage (`.json`, `.csv`). This guarantees zero installation friction, instant setup in automated test environments, and 100% portability.

### Rule 8: Offline Testability & Fallback Resilience
- The system must function completely and pass all unit/integration tests even when offline or when `claude` CLI / `CLAUDE_KEY` is unavailable.
- Implement an automated heuristic fallback for disambiguation and reminder generation when the LLM runner detects that the CLI is absent or returns an error.

### Rule 9: Non-Interactive, Idempotent Execution in `run.yaml`
- In accordance with AIntropy assignment grading rules, all commands defined in `run.yaml` (`setup_commands`, `run_commands`, `test_commands`) must be strictly non-interactive (no terminal prompts or blocking inputs) and idempotent.
- Provide clear CLI flags (`--non-interactive`, `--sample-data`, `--export-path`, `--auto-approve-clean`) for automated evaluators.

---

## 3. Code Quality & Standards

- **Formatting & Style**: PEP 8 compliance, clear docstrings, and full type hinting across all modules.
- **Error Handling**: Custom typed exceptions (`TimecardValidationError`, `PunchSequenceError`, `ApprovalGateBlockedError`, `AuditIntegrityError`).
- **Test Coverage**: Comprehensive unit test suite covering 100% of calculation edge cases (e.g., California 7th-day overtime, midnight shifts, leap years, missing punch sequences, tamper-detection).
- **Documentation**: Professional, human-friendly, slide-ready documentation in `docs/` and thorough specification files in `specs/`.
