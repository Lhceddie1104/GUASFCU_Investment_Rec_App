"""The rec in the credit union's own Excel format."""

from datetime import datetime
from io import BytesIO

import openpyxl
import pytest

from app.formula_values import value_of
from app.old_format import build_old_format
from app.reconcile import reconcile


@pytest.fixture
def rec(report, config, gl_accounts):
    return reconcile(report, config, gl_accounts, settlement_figure=-126051.09)


def open_rec(rec, values=True):
    return openpyxl.load_workbook(BytesIO(build_old_format(rec)), data_only=values)


def test_it_has_the_same_tabs_and_cells(rec):
    book = open_rec(rec)
    assert book.sheetnames == ["Cover Page", "Entries"]
    entries = book["Entries"]
    assert entries["D3"].value == datetime(2026, 3, 31)
    assert (entries["A23"].value, entries["B23"].value) == (8, "MBS - Fixed Rate")
    assert entries["C24"].value == 14210.48                                       # MBS principal paydown
    assert (entries["O25"].value, entries["P25"].value) == (100100, 200100)       # debit and credit
    assert entries["T25"].value == 17515.65                                       # MBS plus CMO paydown
    assert entries["T33"].value == 612.50                                         # interest bought


def test_every_placeholder_is_filled(rec):
    cells = [cell.value for sheet in open_rec(rec) for row in sheet.iter_rows() for cell in row]
    assert not [value for value in cells if isinstance(value, str) and "{" in value]


def test_cover_page_compares_wisdom_to_the_report(rec):
    cover = open_rec(rec)["Cover Page"]
    assert (cover["C16"].value, cover["D16"].value, cover["G16"].value) == (200100, 1133661.52, 0)
    assert cover["U16"].value == 36.00  # the planted mistake


def test_cover_page_is_left_to_fill_in_without_exports(report, config):
    cover = open_rec(reconcile(report, config))["Cover Page"]
    assert cover["D16"].value is None
    assert not cover["G16"].value


def test_settlement_total_matches_the_app(rec, report, config):
    entries = open_rec(rec)["Entries"]
    assert entries["O61"].value == rec.settlement_net
    assert (entries["S62"].value, entries["S63"].value) == (0.03, -0.03)
    in_transit = reconcile(report, config, interest_in_transit=True)
    assert open_rec(in_transit)["Entries"]["O61"].value == in_transit.settlement_net
    already_posted = reconcile(report, config, cd_trades_posted=True)
    assert open_rec(already_posted)["Entries"]["O61"].value == already_posted.settlement_net


def test_lists_under_the_entries(rec):
    rows = list(open_rec(rec)["Entries"].iter_rows(min_row=73, min_col=13, max_col=20, values_only=True))
    found = {row[0]: row for row in rows if row[0]}
    assert rows[2][:4] == ("Maple Street Bank", "00000AAA1", 100100, 220100)
    assert "March CD principal at maturity - Section V-P" in found
    assert found["Cedar Valley Bank"][2:7] == (210300, 100100, None, None, 150000)
    assert found["U.S. Treasury Note"][2:8] == (200310, 100100, None, None, 98500, 612.50)


def test_value_of_treats_blank_cells_like_excel():
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Entries"
    sheet["A1"], sheet["A3"] = 5, 0
    sheet["B1"], sheet["B2"] = '=IF(A2="","",A1-A2)', '=IF(A3="","",ROUND(SUM(A1:A3)/3,2))'
    sheet["B3"] = "=-(ABS(Entries!A1-7)+A2)"
    assert [float(value_of(book, "Entries", cell)) for cell in ("B1", "B2", "B3")] == [0, 1.67, -2]
