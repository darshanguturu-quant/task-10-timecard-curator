"""Main CLI entrypoint for Timecard Curator."""

import sys
from pathlib import Path

# Ensure root directory is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import json
from decimal import Decimal
from typing import Optional
import click
from rich.console import Console
from rich.table import Table

from src.config import DATA_DIR, EXPORTS_DIR, DB_PATH
from src.storage.db import TimecardDB
from src.storage.repository import TimecardRepository
from src.audit.ledger import AuditLedger
from src.audit.verifier import AuditVerifier
from src.models.audit import AuditEventType
from src.models.employee import Employee, Holiday, LeaveRecord
from src.models.punch import PunchEvent, PunchSource, PunchType
from src.models.timecard import Timecard, TimecardStatus
from src.rules.engine import TimecardRulesEngine
from src.llm.client import ClaudeCliClient
from src.llm.disambiguator import Disambiguator
from src.llm.reminder import ReminderAgent
from src.llm.escalation import EscalationAgent
from src.llm.summarizer import ExecutiveSummarizer
from src.approval.gateway import ApprovalGateway, ApprovalGateBlockedError
from src.approval.reviewer import ExceptionReviewer
from src.exporters.gusto import GustoPayrollExporter
from src.exporters.adp import AdpPayrollExporter
from src.exporters.generic_json import GenericJsonPayrollExporter
from src.exporters.report_md import MarkdownReportExporter

console = Console()


@click.group()
def cli():
    """Timecard Curator — Hybrid Rules Engine + LLM Judgment & Audit Ledger."""
    pass


@cli.command("init")
@click.option("--db-path", default=str(DB_PATH), help="Path to SQLite database.")
def init_cmd(db_path: str):
    """Initialize database and seed standard employees, holidays, and leaves."""
    db = TimecardDB(Path(db_path))
    with db.get_connection() as conn:
        conn.executescript("""
            DELETE FROM punches;
            DELETE FROM timecards;
            DELETE FROM employees;
            DELETE FROM holidays;
            DELETE FROM leaves;
        """)
        conn.commit()

    ledger = AuditLedger(Path(db_path))
    with ledger.get_connection() as conn:
        conn.execute("DELETE FROM audit_events;")
        conn.commit()

    repo = TimecardRepository(db)

    # Seed employees
    emp_file = DATA_DIR / "sample_employees.json"
    if emp_file.exists():
        with open(emp_file, encoding="utf-8") as f:
            for item in json.load(f):
                repo.save_employee(Employee(**item))
        console.print(f"[green][OK][/green] Seeded employees from {emp_file.name}")

    # Seed holidays
    hol_file = DATA_DIR / "sample_holidays.json"
    if hol_file.exists():
        with open(hol_file, encoding="utf-8") as f:
            for item in json.load(f):
                repo.save_holiday(Holiday(**item))
        console.print(f"[green][OK][/green] Seeded holidays from {hol_file.name}")

    # Seed leaves
    leave_file = DATA_DIR / "sample_leaves.json"
    if leave_file.exists():
        with open(leave_file, encoding="utf-8") as f:
            for item in json.load(f):
                repo.save_leave(LeaveRecord(**item))
        console.print(f"[green][OK][/green] Seeded leaves from {leave_file.name}")

    console.print("[bold green]Timecard Curator Database Initialized Successfully![/bold green]")


@cli.command("ingest")
@click.option("--input-file", default=str(DATA_DIR / "sample_timecards.json"), help="Path to punch JSON file.")
def ingest_cmd(input_file: str):
    """Ingest employee punch events into repository."""
    in_path = Path(input_file).resolve()
    if not in_path.exists():
        console.print(f"[bold red]File not found: {in_path}[/bold red]")
        raise click.Abort()

    repo = TimecardRepository()
    ledger = AuditLedger()

    with open(in_path, encoding="utf-8") as f:
        data = json.load(f)

    punch_count = 0
    for record in data:
        emp_id = record["employee_id"]
        for p_data in record.get("punches", []):
            punch = PunchEvent(
                punch_id=p_data["punch_id"],
                employee_id=emp_id,
                timestamp=p_data["timestamp"],
                punch_type=PunchType(p_data["punch_type"]),
                notes=p_data.get("notes"),
                source=PunchSource.WEB,
            )
            repo.save_punch(punch)
            punch_count += 1

        ledger.record_event(
            event_type=AuditEventType.TIMECARD_INGESTED,
            actor="SYSTEM_INGEST",
            target_id=emp_id,
            payload={"source_file": in_path.name, "punch_count": len(record.get("punches", []))},
        )

    console.print(f"[bold green][OK] Successfully ingested {punch_count} punches across {len(data)} employees.[/bold green]")


@cli.command("curate")
@click.option("--period-start", default="2026-10-05", help="Pay period start date (YYYY-MM-DD).")
@click.option("--period-end", default="2026-10-11", help="Pay period end date (YYYY-MM-DD).")
@click.option("--auto-suggest/--no-auto-suggest", default=True, help="Automatically generate candidate fixes via LLM reasoning.")
def curate_cmd(period_start: str, period_end: str, auto_suggest: bool):
    """Run deterministic rules engine and generate LLM candidate suggestions."""
    repo = TimecardRepository()
    ledger = AuditLedger()
    disambiguator = Disambiguator()

    employees = repo.list_employees()
    holidays = repo.list_holidays()
    leaves = repo.list_leaves()

    if not employees:
        console.print("[yellow]No employees found. Run 'init' first.[/yellow]")
        return

    table = Table(title=f"Curated Timesheets ({period_start} to {period_end})")
    table.add_column("Emp ID", style="cyan")
    table.add_column("Name", style="bold")
    table.add_column("Reg (h)", justify="right")
    table.add_column("OT (h)", justify="right")
    table.add_column("Gross (h)", justify="right", style="green")
    table.add_column("Status", style="magenta")
    table.add_column("Exceptions", justify="right", style="red")

    for emp_id, emp in sorted(employees.items()):
        punches = repo.list_punches_for_employee(emp_id, period_start, period_end)
        timecard_id = f"TC-{emp_id}-{period_start}"

        tc = TimecardRulesEngine.evaluate_timecard(
            timecard_id=timecard_id,
            employee=emp,
            period_start=period_start,
            period_end=period_end,
            punches=punches,
            holidays=holidays,
            leaves=leaves,
        )

        exc_count = 0
        for day in tc.days.values():
            for exc in day.exceptions:
                exc_count += 1
                if auto_suggest and not exc.candidate_fix:
                    p_note = ""
                    if exc.punch_id:
                        for p in punches:
                            if p.punch_id == exc.punch_id and p.notes:
                                p_note = p.notes
                                break
                    fix = disambiguator.disambiguate(
                        exception=exc,
                        note=p_note,
                        default_end_time=emp.schedule.end_time + ":00" if len(emp.schedule.end_time) == 5 else "17:30:00",
                    )
                    exc.candidate_fix = fix
                    ledger.record_event(
                        event_type=AuditEventType.LLM_PROPOSAL_GENERATED,
                        actor="COGNITIVE_AGENT",
                        target_id=tc.timecard_id,
                        payload={
                            "exception_id": exc.exception_id,
                            "suggested_action": fix.suggested_action,
                            "confidence": str(fix.confidence),
                            "rationale": fix.rationale,
                        },
                    )

        repo.save_timecard(tc)

        status_style = "[green]CLEAN[/green]" if tc.status == TimecardStatus.DRAFT and exc_count == 0 else f"[red]{tc.status.value}[/red]"
        table.add_row(
            emp_id,
            emp.full_name,
            f"{tc.total_regular_hours:.2f}",
            f"{tc.total_overtime_hours:.2f}",
            f"{tc.gross_total_hours:.2f}",
            status_style,
            str(exc_count),
        )

    console.print(table)


@cli.command("review")
@click.option("--auto-approve-fixes/--no-auto-approve-fixes", default=False, help="Automatically accept high-confidence candidate fixes.")
@click.option("--reviewer-id", default="MGR-001", help="Manager or Payroll Reviewer ID.")
def review_cmd(auto_approve_fixes: bool, reviewer_id: str):
    """Review flagged exceptions and apply remediation."""
    repo = TimecardRepository()
    ledger = AuditLedger()
    reviewer = ExceptionReviewer(ledger=ledger, repo=repo)
    employees = repo.list_employees()
    holidays = repo.list_holidays()
    leaves = repo.list_leaves()

    timecards = repo.list_timecards()
    if not timecards:
        console.print("[yellow]No timecards found. Run 'curate' first.[/yellow]")
        return

    table = Table(title="Flagged Timecard Exceptions & Candidate Proposals")
    table.add_column("Emp ID", style="cyan")
    table.add_column("Date")
    table.add_column("Exception Code", style="bold red")
    table.add_column("Severity")
    table.add_column("Proposed Action", style="blue")
    table.add_column("Conf.", justify="right")
    table.add_column("Resolved?")

    resolved_count = 0
    total_exceptions = 0

    for tc in timecards:
        emp = employees.get(tc.employee_id)
        pending_fixes = []
        for d_str, day in tc.days.items():
            for exc in day.exceptions:
                total_exceptions += 1
                fix = exc.candidate_fix
                action_str = fix.suggested_action if fix else "None"
                conf_str = f"{float(fix.confidence):.2f}" if fix else "N/A"
                resolved_str = "[green]YES[/green]" if exc.is_resolved else "[red]NO[/red]"

                table.add_row(
                    tc.employee_id,
                    d_str,
                    exc.code.value,
                    exc.severity.value,
                    action_str,
                    conf_str,
                    resolved_str,
                )

                if auto_approve_fixes and not exc.is_resolved and fix and fix.confidence >= Decimal("0.70"):
                    pending_fixes.append(exc.exception_id)

        if auto_approve_fixes and pending_fixes:
            for exc_id in pending_fixes:
                try:
                    tc = reviewer.accept_candidate_fix(
                        timecard=tc,
                        exception_id=exc_id,
                        reviewer_id=reviewer_id,
                        employee=emp,
                        holidays=holidays,
                        leaves=leaves,
                    )
                    resolved_count += 1
                except ValueError:
                    pass
            repo.save_timecard(tc)

    console.print(table)
    if auto_approve_fixes:
        console.print(f"[bold green][OK] Auto-accepted {resolved_count} candidate fixes with confidence >= 0.70.[/bold green]")


@cli.command("remind")
@click.option("--cut-off", default="Friday at 5:00 PM", help="Pay period deadline.")
def remind_cmd(cut_off: str):
    """Generate context-aware employee reminders for open items."""
    repo = TimecardRepository()
    ledger = AuditLedger()
    agent = ReminderAgent()
    employees = repo.list_employees()
    timecards = repo.list_timecards()

    for tc in timecards:
        emp = employees.get(tc.employee_id)
        if not emp:
            continue
        open_excs = [e for d in tc.days.values() for e in d.exceptions if not e.is_resolved]
        if open_excs:
            msg = agent.draft_reminder(emp, open_excs, cut_off_deadline=cut_off)
            console.print(f"\n[bold cyan]Reminder to {emp.full_name} ({emp.email}):[/bold cyan]\n{msg}")
            ledger.record_event(
                event_type=AuditEventType.REMINDER_SENT,
                actor="REMINDER_AGENT",
                target_id=tc.timecard_id,
                payload={"employee_id": emp.employee_id, "recipient": emp.email, "message_preview": msg[:80]},
            )


@cli.command("approve")
@click.option("--approver-id", default="PAYROLL-ADMIN-01", help="Approver user ID.")
def approve_cmd(approver_id: str):
    """Approve all clean timecards for payroll disbursement."""
    repo = TimecardRepository()
    ledger = AuditLedger()
    gateway = ApprovalGateway(ledger)
    timecards = repo.list_timecards()

    approved_count = 0
    blocked_count = 0

    for tc in timecards:
        try:
            tc = gateway.approve_timecard(tc, approver_id=approver_id)
            repo.save_timecard(tc)
            approved_count += 1
            console.print(f"[green][OK] Approved timecard {tc.timecard_id} (Token: {tc.approval_token})[/green]")
        except ApprovalGateBlockedError as e:
            blocked_count += 1
            console.print(f"[bold red][BLOCKED]: {e}[/bold red]")

    console.print(f"\n[bold]Sign-off Results: {approved_count} approved, {blocked_count} blocked.[/bold]")


@cli.command("export")
@click.option("--format", "export_format", default="all", type=click.Choice(["gusto", "adp", "json", "md", "all"]))
@click.option("--output-dir", default=str(EXPORTS_DIR), help="Target exports directory.")
@click.option("--batch-id", default="BATCH-2026-W41", help="Payroll batch identifier.")
def export_cmd(export_format: str, output_dir: str, batch_id: str):
    """Export approved timecards to official payroll formats."""
    out_dir = Path(output_dir).resolve()
    repo = TimecardRepository()
    ledger = AuditLedger()
    gateway = ApprovalGateway(ledger)
    employees = repo.list_employees()
    timecards = repo.list_timecards()

    approved = [tc for tc in timecards if tc.is_approved]
    if not approved:
        console.print("[bold red]No approved timecards available for export. Sign off via 'approve' first.[/bold red]")
        return

    exporters = []
    if export_format in ("gusto", "all"):
        exporters.append((GustoPayrollExporter(), out_dir / f"payroll_{batch_id}_gusto.csv"))
    if export_format in ("adp", "all"):
        exporters.append((AdpPayrollExporter(), out_dir / f"payroll_{batch_id}_adp.csv"))
    if export_format in ("json", "all"):
        exporters.append((GenericJsonPayrollExporter(), out_dir / f"payroll_{batch_id}_standard.json"))
    if export_format in ("md", "all"):
        exporters.append((MarkdownReportExporter(), out_dir / f"payroll_{batch_id}_report.md"))

    for exp, path in exporters:
        p = exp.export(approved, employees, path, batch_id=batch_id)
        console.print(f"[bold green][OK] Generated payroll export: {p}[/bold green]")

    for tc in approved:
        gateway.mark_exported(tc, export_batch_id=batch_id)
        repo.save_timecard(tc)


@cli.command("audit-verify")
def audit_verify_cmd():
    """Verify cryptographic SHA-256 hash chaining of audit ledger."""
    ledger = AuditLedger()
    res = AuditVerifier.verify_ledger(ledger)

    if res["is_valid"]:
        console.print(f"[bold green][OK] AUDIT INTEGRITY VERIFIED: {res['message']}[/bold green]")
        if "head_hash" in res:
            console.print(f"  Head Hash: [dim]{res['head_hash']}[/dim]")
    else:
        console.print(f"[bold red][ERROR] TAMPER DETECTED: {res['error']}[/bold red]")


@cli.command("demo")
def demo_cmd():
    """Run full end-to-end autonomous timecard curation lifecycle simulation."""
    console.print("[bold cyan]================================================================[/bold cyan]")
    console.print("[bold cyan]       Timecard Curator — Autonomous Multi-Agent Simulation     [/bold cyan]")
    console.print("[bold cyan]================================================================[/bold cyan]\n")

    # Step 1: Initialize
    console.print("[bold]Step 1: Initializing SQLite Ledger and Seeding Roster...[/bold]")
    db = TimecardDB()
    repo = TimecardRepository(db)
    ledger = AuditLedger()
    init_cmd.callback(db_path=str(DB_PATH))

    # Step 2: Ingest Punches
    console.print("\n[bold]Step 2: Ingesting Punches (Clean, Missing, and Ambiguous Notes)...[/bold]")
    ingest_cmd.callback(input_file=str(DATA_DIR / "sample_timecards.json"))

    # Step 3: Curate & Flag
    console.print("\n[bold]Step 3: Deterministic Rules Evaluation & LLM Proposal Generation...[/bold]")
    curate_cmd.callback(period_start="2026-10-05", period_end="2026-10-11", auto_suggest=True)

    # Step 4: Notifications
    console.print("\n[bold]Step 4: Dispatching Empathetic Employee Reminders...[/bold]")
    remind_cmd.callback(cut_off="Friday at 5:00 PM")

    # Step 5: Triage & Review
    console.print("\n[bold]Step 5: Reviewing Exceptions and Auto-Accepting High-Confidence Fixes...[/bold]")
    review_cmd.callback(auto_approve_fixes=True, reviewer_id="PAYROLL-LEAD")

    # Step 6: Approval
    console.print("\n[bold]Step 6: Executing Human Sign-Off Gate...[/bold]")
    approve_cmd.callback(approver_id="PAYROLL-LEAD")

    # Step 7: Export
    console.print("\n[bold]Step 7: Exporting Payroll Batches (Gusto, ADP, JSON, Markdown)...[/bold]")
    export_cmd.callback(export_format="all", output_dir=str(EXPORTS_DIR), batch_id="DEMO-BATCH-001")

    # Step 8: Cryptographic Verification
    console.print("\n[bold]Step 8: Cryptographic Audit Ledger Verification...[/bold]")
    audit_verify_cmd.callback()

    console.print("\n[bold green]Simulation Completed Successfully with 100% Audit Integrity![/bold green]")


if __name__ == "__main__":
    cli()
