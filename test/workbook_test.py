"""The Excel workbook."""

from io import BytesIO

import openpyxl
import pytest

from app.reconcile import reconcile
from app.workbook import build_workbook


@pytest.fixture
def rec(report, config, gl_accounts):
    return reconcile(report, config, gl_accounts, settlement_figure=-126051.09)


def open_workbook(rec, values):
    return openpyxl.load_workbook(BytesIO(build_workbook(rec)), data_only=values)


def test_report_numbers_sit_in_the_old_recs_cells(rec):
    sheet = open_workbook(rec, values=True)["Reportfolio Report"]
    assert sheet["B23"].value == "MBS - Fixed Rate"
    assert sheet["C24"].value == 14210.48      # MBS Prin Paydown
    assert sheet["H23"].value == -310.15       # MBS Amort MTD
    assert sheet["I18"].value == 591320.75     # Treasury Book Value


def test_amounts_are_formulas_saved_with_their_values(rec):
    formula = open_workbook(rec, values=False)["Journal Entries"]["F5"].value
    assert formula == "=ABS('Reportfolio Report'!C24+'Reportfolio Report'!C54)"
    assert open_workbook(rec, values=True)["Journal Entries"]["F5"].value == 17515.65


def test_cover_page_shows_each_status(rec):
    sheet = open_workbook(rec, values=True)["Cover Page"]
    statuses = {row[2]: row[6] for row in sheet.iter_rows(min_row=5, max_row=16, values_only=True)}
    assert statuses[200100] == "Ties"
    assert statuses[200300] == "Review"


def test_write_off_entry(rec):
    sheet = open_workbook(rec, values=True)["Journal Entries"]
    [row] = [row for row in sheet.iter_rows(values_only=True) if row[0] == "Difference to write off"]
    assert row[3:6] == (100100, 900100, 0.03)  # debit settlement, credit write-off


def test_a_new_security_group_gets_its_own_rows(report, config):
    report.activity["Floating Rate Notes"] = dict(report.activity["CMOs - Fixed Rate"])
    sheet = open_workbook(reconcile(report, config), values=True)["Reportfolio Report"]
    assert sheet["B76"].value == "Floating Rate Notes"
