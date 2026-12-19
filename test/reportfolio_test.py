"""Reading numbers out of the Reportfolio PDF."""

from datetime import date
from io import BytesIO

import pytest
from pypdf import PdfReader, PdfWriter

from app.reportfolio import (CD_GROUP, TOTAL, ReportError, amounts_in, column_of, issuer_in, read_report, to_number)
from conftest import SAMPLE_PDF


def test_to_number():
    assert to_number("$1,234.56") == 1234.56
    assert to_number("($9.10)") == -9.10  # parentheses mean negative
    assert to_number("12") == 12


def test_amounts_in_skips_dates_and_rates():
    line = "BANK $931.51 4.3500 ($10.00) 9/1/2026 $1,000,000.00"
    assert amounts_in(line) == [931.51, -10.00, 1000000.00]


def test_issuer_in():
    assert issuer_in("00000AAA1 MAPLE STREET BANK $310.40 $931.51") == "MAPLE STREET BANK"
    assert issuer_in("00000AAA1 MAPLE STREET BANK 4.100 $150,000.00") == "MAPLE STREET BANK"


def test_column_of_uses_the_right_edge():
    assert column_of({"text": "$5.00", "x1": 388}) == "c2"
    assert column_of({"text": "($5.00)", "x1": 390.5}) == "c2"  # the ')' sticks out past the column


def test_column_of_refuses_to_guess():
    with pytest.raises(ReportError, match="layout has changed"):
        column_of({"text": "$5.00", "x1": 340})


def test_read_report_activity(report):
    assert report.date == date(2026, 3, 31)
    assert report.groups == ["US Treasury Notes & Bonds", "MBS - Fixed Rate", CD_GROUP, "CMOs - Fixed Rate"]
    assert report.counts["MBS - Fixed Rate"] == 8
    mbs = report.activity["MBS - Fixed Rate"]
    assert mbs["Prin Paydown"] == 14210.48
    assert mbs["Amort MTD"] == -310.15
    assert mbs["Purchases"] == 0
    assert report.activity[TOTAL]["Par Value"] == 2120736.02


def test_read_report_cds_and_interest_bought(report):
    assert report.cd_coupons == [
        {"cusip": "00000AAA1", "issuer": "MAPLE STREET BANK", "amount": 931.51},
        {"cusip": "00000BBB2", "issuer": "HARBOR POINT CRED UN", "amount": 484.93},
    ]
    assert report.cd_coupon_total == 1416.44
    assert report.cds[1] == {"cusip": "00000BBB2", "issuer": "HARBOR POINT CRED UN", "par": 250000.00,
                             "accrued": 945.20, "coupon": 484.93, "matures": "9/16/2028"}
    assert report.cds[0]["par"] == 0  # it matured
    # the sample also buys a Treasury, which is not a CD and must be left out
    assert [(p["issuer"], p["amount"], p["interest"]) for p in report.purchases] == [
        ("U.S. Treasury Note", 98500, 612.50), ("CEDAR VALLEY BANK", 150000, 0)]
    assert [p["issuer"] for p in report.cd_purchases] == ["CEDAR VALLEY BANK"]
    assert report.cd_maturities == [{"cusip": "00000AAA1", "issuer": "MAPLE STREET BANK", "amount": 100000}]
    assert report.interest_bought["US Treasury Notes & Bonds"] == 612.50


def test_read_report_rejects_a_file_that_is_not_a_pdf():
    with pytest.raises(ReportError, match="could not be read"):
        read_report(BytesIO(b"this is not a pdf"))


def test_read_report_rejects_a_pdf_without_the_sections():
    writer = PdfWriter()
    writer.add_page(PdfReader(SAMPLE_PDF).pages[0])
    other_pdf = BytesIO()
    writer.write(other_pdf)
    with pytest.raises(ReportError, match="no 'FAS Port Acct Summary' section"):
        read_report(other_pdf)
