"""Reading Wisdom's GL exports."""

from datetime import date
from io import BytesIO

import pytest

from app.wisdom import ExportError, GLAccount, Posting, clean, read_gl_export
from conftest import SAMPLE_PDF


def test_read_gl_export(gl_accounts):
    [book_value] = [account for account in gl_accounts if account.number == "200100"]
    assert (book_value.start, book_value.end) == (date(2026, 1, 1), date(2026, 4, 9))
    assert book_value.postings[0].amount == -17515.65  # credits are negative
    assert book_value.balance_on(date(2026, 3, 31)) == 1133661.52


def test_balance_on_ignores_later_postings():
    account = GLAccount("1", "Test", date(2026, 1, 1), date(2026, 4, 30), 100.0, [
        Posting(date(2026, 3, 31), "", "", 50.0),
        Posting(date(2026, 4, 1), "", "", 999.0),
    ])
    assert account.balance_on(date(2026, 3, 31)) == 150.0
    assert account.balance_on(date(2026, 2, 28)) == 100.0


def test_clean_removes_the_tab_code():
    assert clean("Int Accrual_x0009_Agencies 3/26") == "Int Accrual Agencies 3/26"


def test_read_gl_export_names_the_bad_file():
    with pytest.raises(ExportError, match="notes.xlsx is not a Wisdom"):
        read_gl_export(BytesIO(b"not a spreadsheet"), "notes.xlsx")
    with pytest.raises(ExportError):
        read_gl_export(SAMPLE_PDF)
