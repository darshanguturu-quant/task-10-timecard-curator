"""Unit tests for Gusto, ADP, JSON, and Markdown payroll exporters."""

import csv
from decimal import Decimal
import json
from pathlib import Path
import pytest

from src.exporters.gusto import GustoPayrollExporter
from src.exporters.adp import AdpPayrollExporter
from src.exporters.generic_json import GenericJsonPayrollExporter
from src.exporters.report_md import MarkdownReportExporter
from src.models.timecard import Timecard, TimecardStatus


@pytest.fixture
def sample_approved_timecards(sample_employee):
    tc = Timecard(
        timecard_id="TC-EXP-TEST",
        employee_id=sample_employee.employee_id,
        period_start="2026-10-05",
        period_end="2026-10-11",
        status=TimecardStatus.APPROVED,
        total_regular_hours=Decimal("40.00"),
        total_overtime_hours=Decimal("5.00"),
        total_doubletime_hours=Decimal("1.00"),
        total_holiday_hours=Decimal("8.00"),
        total_pto_hours=Decimal("0.00"),
        gross_total_hours=Decimal("54.00"),
        is_approved=True,
        approval_token="testtoken1234567",
    )
    return [tc], {sample_employee.employee_id: sample_employee}


def test_gusto_payroll_exporter(tmp_path, sample_approved_timecards):
    """Verify Gusto CSV export headers and data integrity."""
    tcs, emps = sample_approved_timecards
    out_file = tmp_path / "gusto.csv"
    exporter = GustoPayrollExporter()
    p = exporter.export(tcs, emps, out_file, batch_id="B-001")
    assert p.exists()

    with open(p, encoding="utf-8") as f:
        reader = list(csv.reader(f))
        headers = reader[0]
        assert "employee_id" in headers
        assert "regular_hours" in headers
        assert "overtime_hours" in headers
        assert "approval_token" in headers

        row = reader[1]
        assert row[0] == "EMP-TEST-001"
        assert row[3] == "40.00"
        assert row[4] == "5.00"
        assert row[9] == "testtoken1234567"


def test_adp_payroll_exporter(tmp_path, sample_approved_timecards):
    """Verify ADP Workforce Now CSV export codes."""
    tcs, emps = sample_approved_timecards
    out_file = tmp_path / "adp.csv"
    exporter = AdpPayrollExporter()
    p = exporter.export(tcs, emps, out_file, batch_id="B-001")
    assert p.exists()

    with open(p, encoding="utf-8") as f:
        reader = list(csv.reader(f))
        headers = reader[0]
        assert headers == ["Co Code", "Batch ID", "File #", "Earnings Code", "Hours"]

        # Check rows for REG, OVT, DBL, HOL
        codes = [r[3] for r in reader[1:]]
        assert "REG" in codes
        assert "OVT" in codes
        assert "DBL" in codes
        assert "HOL" in codes


def test_generic_json_and_markdown_exporters(tmp_path, sample_approved_timecards):
    """Verify structured JSON and Markdown period summary outputs."""
    tcs, emps = sample_approved_timecards

    # JSON export
    json_path = tmp_path / "payroll.json"
    GenericJsonPayrollExporter().export(tcs, emps, json_path, batch_id="B-001")
    assert json_path.exists()
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)
        assert data["batch_id"] == "B-001"
        assert data["total_timecards"] == 1
        assert data["timecards"][0]["employee_id"] == "EMP-TEST-001"

    # Markdown export
    md_path = tmp_path / "report.md"
    MarkdownReportExporter().export(tcs, emps, md_path, batch_id="B-001")
    assert md_path.exists()
    content = md_path.read_text(encoding="utf-8")
    assert "# Pay Period Summary Report — Batch B-001" in content
    assert "Alice Tester" in content
    assert "54.00h" in content
