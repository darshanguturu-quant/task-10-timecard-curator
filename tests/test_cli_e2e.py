"""End-to-end integration tests for Timecard Curator CLI commands."""

from click.testing import CliRunner
import pytest

from src.main import cli


def test_cli_help():
    """Verify CLI help display."""
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "Timecard Curator" in result.output
    assert "curate" in result.output
    assert "approve" in result.output


def test_cli_lifecycle_end_to_end(tmp_path):
    """Verify complete sequential CLI execution."""
    runner = CliRunner()
    db_file = tmp_path / "test_cli.db"
    export_dir = tmp_path / "exports"

    # 1. Init
    res_init = runner.invoke(cli, ["init", "--db-path", str(db_file)])
    assert res_init.exit_code == 0
    assert "Initialized Successfully" in res_init.output

    # 2. Ingest
    res_ingest = runner.invoke(cli, ["ingest"])
    assert res_ingest.exit_code == 0
    assert "Successfully ingested" in res_ingest.output

    # 3. Curate
    res_curate = runner.invoke(cli, ["curate", "--auto-suggest"])
    assert res_curate.exit_code == 0
    assert "Curated Timesheets" in res_curate.output

    # 4. Review with auto fixes
    res_review = runner.invoke(cli, ["review", "--auto-approve-fixes"])
    assert res_review.exit_code == 0

    # 5. Remind
    res_remind = runner.invoke(cli, ["remind"])
    assert res_remind.exit_code == 0

    # 6. Approve
    res_approve = runner.invoke(cli, ["approve"])
    assert res_approve.exit_code == 0
    assert "Sign-off Results" in res_approve.output

    # 7. Export
    res_export = runner.invoke(cli, ["export", "--format", "all", "--output-dir", str(export_dir)])
    assert res_export.exit_code == 0

    # 8. Audit Verify
    res_audit = runner.invoke(cli, ["audit-verify"])
    assert res_audit.exit_code == 0
    assert "AUDIT INTEGRITY VERIFIED" in res_audit.output


def test_cli_demo_command():
    """Verify demo subcommand executes cleanly."""
    runner = CliRunner()
    result = runner.invoke(cli, ["demo"])
    assert result.exit_code == 0
    assert "Simulation Completed Successfully" in result.output
