"""Make the fictional report and GL exports used by the demo page and the tests.

Nothing here is real: the credit union, the securities, the CUSIPs and the GL numbers are invented.
The files copy the layout of the real ones, so the same code reads both. One posting mistake is
planted in the GL exports (see PLANTED_*) so that the demo shows what the app catches.

Only needed to change the sample:  pip install reportlab  then  python -m sample_data.make_sample_data
"""

from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from reportlab.pdfgen import canvas

from app.gl_config import EXAMPLE_CONFIG, load_gl_config
from app.reconcile import compare_cds_to_gl, compare_to_gl
from app.journal_entries import build_entries
from app.reportfolio import CD_GROUP, COLUMN_EDGES, FIELD_GRID, TOTAL, read_report

FOLDER = Path(__file__).parent
MONTH_END = datetime(2026, 3, 31)

# The accretion entry for Agencies is "typed" with two digits swapped: 184.25 becomes 148.25
PLANTED_AMOUNT, PLANTED_TYPO = 184.25, 148.25

# Non-zero Section I-E fields for each security group, with its number of securities
GROUPS = {
    "US Treasury Notes & Bonds": (3, {
        "Purchases": 98500.00, "Purchases Count": 1, "Accret MTD": 184.25, "Accret YTD": 498.10,
        "Par Value": 600000.00, "Market Value": 588240.00, "Book Value": 591320.75, "Accrued Int EOM": 2815.60,
        "Accrued Int MTD": 1240.30, "Accrued Int YTD": 3305.45, "Int Payment MTD": 1875.00,
        "Principal Cost": 590822.65, "Chg Unrealized G/L": -1420.60, "Depreciation": -3080.75,
        "Market Gain/Loss": -3080.75}),
    "MBS - Fixed Rate": (8, {
        "Prin Reduction": 14210.48, "Prin Paydown": 14210.48, "YTD Prin Reduction": 41870.22,
        "YTD Prin Paid": 41870.22, "Accret MTD": 22.40, "Accret YTD": 66.90, "Amort MTD": -310.15,
        "Amort YTD": -942.35, "Par Value": 910400.12, "Market Value": 842115.30, "Book Value": 921644.08,
        "Accrued Int EOM": 1720.90, "Accrued Int MTD": 1720.90, "Accrued Int YTD": 5240.75,
        "Int Payment MTD": 1748.35, "Principal Cost": 930118.40, "Chg Unrealized G/L": 2305.11,
        "Depreciation": -79528.78, "Market Gain/Loss": -79528.78}),
    CD_GROUP: (3, {
        "Purchases": 150000.00, "Purchases Count": 1, "Matured": 100000.00, "Par Value": 400000.00,
        "Market Value": 399120.00, "Book Value": 400000.00, "Accrued Int EOM": 1105.20,
        "Accrued Int MTD": 1290.45, "Accrued Int YTD": 3702.15, "Int Payment MTD": 1416.44,
        "Principal Cost": 400000.00, "Chg Unrealized G/L": -120.00, "Depreciation": -880.00,
        "Market Gain/Loss": -880.00}),
    "CMOs - Fixed Rate": (2, {
        "Prin Reduction": 3305.17, "Prin Paydown": 3305.17, "YTD Prin Reduction": 9984.61,
        "YTD Prin Paid": 9984.61, "Amort MTD": -41.22, "Amort YTD": -128.60, "Par Value": 210335.90,
        "Market Value": 188420.75, "Book Value": 212017.44, "Accrued Int EOM": 498.12,
        "Accrued Int MTD": 498.12, "Accrued Int YTD": 1522.36, "Int Payment MTD": 505.94,
        "Principal Cost": 213400.00, "Chg Unrealized G/L": 611.08, "Depreciation": -23596.69,
        "Market Gain/Loss": -23596.69}),
}
INTEREST_BOUGHT = {"US Treasury Notes & Bonds": 612.50}

# CUSIP, issuer, beginning accrued, accrued this month, coupon paid, par, and what happened this month
CDS = [
    ("00000AAA1", "MAPLE STREET BANK", 621.11, 310.40, 931.51, 0.00, "Matured 3/16/2026"),
    ("00000BBB2", "HARBOR POINT CRED UN", 610.08, 820.05, 484.93, 250000.00, ""),
    ("00000CCC3", "CEDAR VALLEY BANK", 0.00, 160.00, 0.00, 150000.00, "Bought 3/23/2026"),
]


def money(value):
    return f"${value:,.2f}" if value >= 0 else f"(${-value:,.2f})"


class ReportPages:
    """Writes lines of text to a landscape PDF, with a bookmark for each section."""

    def __init__(self, path):
        self.pdf = canvas.Canvas(str(path), pagesize=(792, 612))

    def start(self, section, bookmark=None):
        if bookmark:
            self.pdf.bookmarkPage(bookmark)
            self.pdf.addOutlineEntry(bookmark, bookmark)
        self.pdf.setFont("Helvetica", 7.5)
        self.y = 580
        self.line(f"{section}     Date: {MONTH_END:%d-%b-%y}")
        self.line("Sample Federal Credit Union (fictional data for demonstration only)")

    def line(self, text):
        self.pdf.drawString(30, self.y, text)
        self.y -= 12

    def end(self):
        self.pdf.showPage()

    def block(self, count, name, values):
        """One security group of Section I-E: 6 lines, numbers right-aligned under their columns."""
        for number, fields in enumerate(FIELD_GRID):
            if number == 1:
                self.pdf.drawString(30, self.y, str(count))
                self.pdf.drawString(48, self.y, name)
            for column, field in fields.items():
                value = values.get(field, 0)
                text = str(int(value)) if "Count" in field else money(value)
                self.pdf.drawRightString(COLUMN_EDGES[column] + 2.5 * (value < 0), self.y, text)
            self.y -= 12


def make_report(path):
    """The sample Reportfolio PDF, holding only the sections the app reads."""
    total = {field: round(sum(values.get(field, 0) for _, values in GROUPS.values()), 2)
             for line in FIELD_GRID for field in line.values()}
    count = sum(number for number, _ in GROUPS.values())
    pages = ReportPages(path)

    pages.start("Portfolio Accounting Report", "Cover Page")
    pages.end()

    pages.start("Portfolio Activity Summary by Security Group  Section I-E", "FAS Port Acct Summary")
    for name, (number, values) in GROUPS.items():
        pages.block(number, name, values)
    pages.block(count, TOTAL, total)
    pages.end()

    pages.start("TOTAL ACCRUED INTEREST REPORT  Section IV-E", "Accrued Interest Totals")
    for name, number, values in [(n, c, v) for n, (c, v) in GROUPS.items()] + [(TOTAL, count, total)]:
        bought = sum(INTEREST_BOUGHT.values()) if name == TOTAL else INTEREST_BOUGHT.get(name, 0)
        paid, accrued, ending = values["Int Payment MTD"], values["Accrued Int MTD"], values["Accrued Int EOM"]
        beginning = ending + paid - accrued - bought
        pages.line(" ".join([f"{number} {name}", *map(money, (beginning, accrued, paid, ending, accrued / 31))]))
        pages.line(" ".join(map(money, (0, bought, 0))))
    pages.end()

    pages.start(f"ACCRUED INTEREST RECONCILIATION  Section IV-H  {CD_GROUP}", "Accrued Interest Detail - BUL")
    for cusip, issuer, beginning, accrued, paid, par, event in CDS:
        amounts = (beginning, accrued, paid, beginning + accrued - paid, accrued / 31)
        pages.line(" ".join([cusip, issuer, *map(money, amounts)]))
        matures = "9/16/2028" if par else "3/16/2026"
        pages.line(f"Monthly 3/16/2025 {matures} 4.2500 {money(par)} $0.00 $0.00 $0.00")
        pages.line(f"{event} AFS")
    beginning, accrued, paid = (sum(cd[column] for cd in CDS) for column in (2, 3, 4))
    amounts = (beginning, accrued, paid, beginning + accrued - paid, accrued / 31)
    pages.line(" ".join([f"{len(CDS)} Total", *map(money, amounts)]))
    pages.end()

    pages.start("TRANSACTIONS: Purchased  Section V-O", "Transactions - Purchased")
    for cusip, issuer, principal, interest, group in [
        ("00000DDD4", "U.S. Treasury Note", 98500.00, 612.50, "US Treasury Notes & Bond 2-10 Yrs"),
        ("00000CCC3", "CEDAR VALLEY BANK", 150000.00, 0.00, "Certificates of Deposit - FR Actual/365"),
    ]:
        pages.line(f"{cusip} {issuer} 4.100 {money(principal)} 100.00000 4.100 1.000 0.974 4.100")
        pages.line(f"AFS 3/23/2026 0 % {money(principal)}")
        pages.line(f"3/23/2028 $0 {money(principal)} {money(interest)}")
        pages.line(group)
    pages.end()

    pages.start("TRANSACTIONS: Sold/Called/Matured  Section V-P", "Transactions - Sold/Called/Matured")
    pages.line("00000AAA1 MAPLE STREET BANK $100,000.00 $100,000.00 100.000000")
    pages.line("AFS 3/16/2026 4.250 $0.00 $0.00 $100,931.51")
    pages.line("0.00% 4.25 1.00000000 $0.00 $0.00 $931.51 $0.00")
    pages.line("Matured 3/16/2026 Certificates of Dep $100,000.00 $0.00 $100,000.00 $100,000.00 $0.00")
    pages.end()
    pages.pdf.save()


def make_gl_exports(report_path, folder):
    """One Wisdom-style export per GL account, with this month's entries posted (and one typo)."""
    report, config = read_report(report_path), load_gl_config(EXAMPLE_CONFIG)
    entries = build_entries(report, config)
    accounts = [(line.account, f"{line.asset_class} {line.name}", line.report_balance)
                for line in compare_to_gl(report, config, {}) + compare_cds_to_gl(report, config, {})]
    accounts.append((config["settlement"], "Settlement account", 52310.44))
    for number, name, ending in accounts:
        postings = [(entry, entry.amount if entry.debit == number else -entry.amount)
                    for entry in entries if number in (entry.debit, entry.credit)]
        postings = [(f"{entry.kind} {entry.asset_class} 3/26", amount) for entry, amount in postings]
        postings += [("CD interest accrual 3/26", cd[3]) for cd in CDS if config["cds"][cd[0]]["interest"] == number]
        starting = ending - sum(amount for _, amount in postings)

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Sample Federal Credit Union", "Detailed Trial Balance Report",
                      f"Reporting Period: Custom Range; GL: {number};", "",
                      "From: 1/1/2026 To: 4/9/2026", "Produced: 4/9/2026"])
        sheet.append(["", "", "", number, "", "", "", name.upper(), f"Starting Balance:   {starting:,.2f}"])
        balance = starting
        for description, amount in postings:
            if abs(amount) == PLANTED_AMOUNT:
                amount = PLANTED_TYPO if amount > 0 else -PLANTED_TYPO
            balance += amount
            sheet.append([MONTH_END, datetime(2026, 4, 8), "Invest Rec 3/26", "", "", "",
                          description, "01",
                          max(amount, 0), min(amount, 0), round(balance, 2)])
        sheet.append(["", "Net Activity:", "", "", "", "", "", "", round(balance - starting, 2)])
        workbook.save(folder / f"TrialBalance_{number}.xlsx")


if __name__ == "__main__":
    make_report(FOLDER / "sample_report.pdf")
    (FOLDER / "gl_exports").mkdir(exist_ok=True)
    make_gl_exports(FOLDER / "sample_report.pdf", FOLDER / "gl_exports")
