"""Read a monthly Reportfolio PDF and return the numbers the reconciliation needs.

Five sections of the report are used. Each one is found by its PDF bookmark:

    Section I-E   Portfolio Activity Summary   the main table, one block per security group
    Section IV-E  Accrued Interest Totals      interest bought with new purchases
    Section IV-H  Accrued Interest Detail      each CD: par, accrued interest, coupon paid, maturity date
    Section V-O   Transactions - Purchased     everything bought this month
    Section V-P   Transactions - Sold/...      CDs that matured this month
"""

import re
from dataclasses import dataclass
from datetime import date, datetime

import pdfplumber
import pypdf

TOTAL = "Total Portfolio"
CD_GROUP = "Certificates of Deposit - FR"

MONEY = re.compile(r"\(?\$[\d,]+\.\d{2}\)?")       # $1,234.56 or ($1,234.56)
CUSIP = re.compile(r"[0-9A-Z]{8}\d")               # 9 characters, ending in a digit
DATE = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")

# Section I-E prints each security group as a block of 6 lines by 8 columns.
# Blank cells disappear from the PDF text, so a number's column is found from
# the position of its right edge (in points), not from its order in the line.
COLUMN_EDGES = {"c1": 302, "c2": 388, "cntA": 417, "c3": 490, "cntB": 516, "c4": 589, "c5": 679, "c6": 763}

# FIELD_GRID[line][column] = field name, copied from the report's 6-line header
FIELD_GRID = [
    {"c1": "Prin Reduction", "c2": "Purchases", "cntA": "Purchases Count", "c3": "Accret TD",
     "c4": "Accret MTD", "c5": "Par Value", "c6": "Accrued Int EOM"},
    {"c1": "Prin Receivable", "c2": "Sales", "c3": "Amort TD",
     "c4": "Amort MTD", "c5": "Market Value", "c6": "Accrued Int MTD"},
    {"c1": "Prin Paydown", "c2": "Calls", "c3": "Remain Accret", "cntB": "Accret Count",
     "c4": "Accret YTD", "c5": "Book Value", "c6": "Accrued Int YTD"},
    {"c1": "YTD Prin Reduction", "c2": "Matured", "c3": "Remain Amort", "cntB": "Amort Count",
     "c4": "Amort YTD", "c5": "Appreciation", "c6": "Int Payment MTD"},
    {"c1": "YTD Prin Paid", "c2": "Profit/(Loss) on Sale", "c3": "Net Remaining",
     "c4": "Principal Cost", "c5": "Depreciation", "c6": "Accrual Adjust"},
    {"c2": "Profit/(Loss) on Call", "c3": "Pre Refund Premium",
     "c4": "Chg Unrealized G/L", "c5": "Market Gain/Loss"},
]
FIELDS = [field for line in FIELD_GRID for field in line.values()]
COUNT_FIELDS = ["Purchases Count", "Accret Count", "Amort Count"]


class ReportError(ValueError):
    """The uploaded file can't be read as a Reportfolio report. The message is shown to the user."""


@dataclass
class Report:
    """The parts of one month's Reportfolio report that the reconciliation uses."""
    date: date
    activity: dict          # {security group: {field: amount}}, including the Total Portfolio row
    counts: dict            # {security group: number of securities}
    interest_bought: dict   # {security group: amount}, including the Total Portfolio row
    cds: list               # [{"cusip", "issuer", "par", "accrued", "coupon", "matures"}], one per CD
    cd_coupon_total: float  # the report's own total, used to check the coupons
    purchases: list         # [{"cusip", "issuer", "group", "amount", "interest"}], all security types
    cd_maturities: list     # [{"cusip", "issuer", "amount"}]

    @property
    def groups(self):
        """Security group names, without the Total Portfolio row."""
        return [group for group in self.activity if group != TOTAL]

    @property
    def cd_coupons(self):
        """The CDs that paid interest this month, as [{"cusip", "issuer", "amount"}]."""
        return [{"cusip": cd["cusip"], "issuer": cd["issuer"], "amount": cd["coupon"]}
                for cd in self.cds if cd["coupon"]]

    @property
    def cd_purchases(self):
        """The purchases that are CDs."""
        return [purchase for purchase in self.purchases if purchase["group"].startswith("Certificates of Dep")]


def to_number(text):
    """'$1,234.56' -> 1234.56, '($9.10)' -> -9.10, '12' -> 12.0"""
    value = float(text.strip("()").replace("$", "").replace(",", ""))
    return -value if text.startswith("(") else value


def amounts_in(line):
    """All dollar amounts in a line of text, left to right."""
    return [to_number(amount) for amount in MONEY.findall(line)]


def read_report(pdf_file):
    """Read every section the reconciliation needs. pdf_file is a path or an open binary file."""
    try:
        bookmarks = find_bookmarks(pdf_file)
        with pdfplumber.open(pdf_file) as pdf:
            def pages(bookmark):
                if bookmark not in bookmarks:
                    raise ReportError(f"This PDF has no '{bookmark}' section. Upload the full Reportfolio report.")
                return [pdf.pages[number] for number in bookmarks[bookmark]]

            summary_pages = pages("FAS Port Acct Summary")
            activity, counts = parse_activity(summary_pages)
            cds, coupon_total = parse_cds(pages("Accrued Interest Detail - BUL"))
            return Report(
                date=parse_report_date(summary_pages[0]),
                activity=activity,
                counts=counts,
                interest_bought=parse_interest_bought(pages("Accrued Interest Totals")),
                cds=cds,
                cd_coupon_total=coupon_total,
                purchases=parse_purchases(pages("Transactions - Purchased")),
                cd_maturities=parse_cd_maturities(pages("Transactions - Sold/Called/Matured")),
            )
    except ReportError:
        raise
    except Exception as error:  # a damaged PDF, or a layout we don't recognize
        raise ReportError("This file could not be read as a Reportfolio PDF.") from error


def find_bookmarks(pdf_file):
    """{bookmark title: range of 0-based page numbers}. A section runs until the next bookmark."""
    reader = pypdf.PdfReader(pdf_file)
    starts = [(item.title, reader.get_destination_page_number(item))
              for item in reader.outline if not isinstance(item, list)]
    ends = [start for _, start in starts[1:]] + [len(reader.pages)]
    return {title: range(start, max(end, start + 1)) for (title, start), end in zip(starts, ends)}


def parse_report_date(page):
    """The month-end date printed in the page header, e.g. 'Date: 30-Nov-26'."""
    match = re.search(r"Date:\s*(\d{1,2}-[A-Za-z]{3}-\d{2})", page.extract_text())
    if not match:
        raise ReportError("No report date was found on the Portfolio Activity Summary page.")
    return datetime.strptime(match.group(1), "%d-%b-%y").date()


def words_by_line(page):
    """The page's words grouped into lines, top to bottom and left to right."""
    lines = {}
    for word in page.extract_words():
        lines.setdefault(round(word["top"]), []).append(word)
    return [sorted(lines[top], key=lambda word: word["x0"]) for top in sorted(lines)]


def column_of(word):
    """The column whose right edge is closest to this number's right edge."""
    edge = word["x1"] - 2.5 if word["text"].endswith(")") else word["x1"]  # ')' sticks out past the column
    column = min(COLUMN_EDGES, key=lambda name: abs(COLUMN_EDGES[name] - edge))
    if abs(COLUMN_EDGES[column] - edge) > 12:
        raise ReportError(f"The report layout has changed: '{word['text']}' is not under any known column.")
    return column


def parse_activity(pages):
    """Section I-E -> {security group: {field: amount}} and {security group: number of securities}."""
    activity, counts = {}, {}
    for page in pages:
        lines = words_by_line(page)
        for i, line in enumerate(lines):
            # A block's 2nd line starts with a count and the group name, e.g. "15 MBS - Fixed Rate"
            if not (line[0]["text"].isdigit() and line[0]["x1"] < 200):
                continue
            group = " ".join(word["text"] for word in line[1:] if word["x1"] < 240)
            values = dict.fromkeys(FIELDS, 0.0)
            for fields, block_line in zip(FIELD_GRID, lines[i - 1:i + 5]):
                for word in block_line:
                    if word["x1"] > 240:  # skip the name column
                        values[fields[column_of(word)]] = to_number(word["text"])
            activity[group], counts[group] = values, int(line[0]["text"])
    if TOTAL not in activity:
        raise ReportError("The Total Portfolio row is missing from the Portfolio Activity Summary.")
    return activity, counts


def parse_interest_bought(pages):
    """Section IV-E -> {security group: accrued interest paid to the seller on new purchases}."""
    lines = [line for page in pages for line in page.extract_text().splitlines()]
    bought = {}
    for line, next_line in zip(lines, lines[1:]):
        match = re.match(r"\d+ (.+?) \(?\$", line)
        if match:
            bought[match.group(1)] = amounts_in(next_line)[1]  # accrual adjust, int bought, int sold
    return bought


def parse_cds(pages):
    """Section IV-H -> every CD in the report, and the report's own total of the coupons paid.

    A CD takes 3 lines. The first has the CUSIP and 5 interest amounts. The second has the
    purchase date, maturity date, rate and par value, which is zero once the CD has matured.
    """
    cds, coupon_total = [], 0.0
    for page in pages:
        text = page.extract_text()
        if CD_GROUP not in text:  # Treasuries, munis and corporates have their own pages
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            words, amounts = line.split(), amounts_in(line)
            if len(amounts) != 5:  # beginning accrued, accrued, coupon paid, ending accrued, daily average
                continue
            if CUSIP.fullmatch(words[0]):
                cds.append({"cusip": words[0], "issuer": issuer_in(line), "par": amounts_in(lines[i + 1])[0],
                            "accrued": amounts[3], "coupon": amounts[2], "matures": DATE.findall(lines[i + 1])[1]})
            elif words[1] == "Total":
                coupon_total = amounts[2]
    return cds, coupon_total


def trade_blocks(pages):
    """Sections V-O and V-P -> each trade's 4 lines. The CUSIP is on the first."""
    for page in pages:
        lines = page.extract_text().splitlines()
        for i, line in enumerate(lines):
            if CUSIP.fullmatch(line.split()[0]):
                yield lines[i:i + 4]


def parse_purchases(pages):
    """Section V-O -> principal and accrued interest paid for each security bought."""
    return [{"cusip": first.split()[0], "issuer": issuer_in(first), "group": group,
             "amount": amounts_in(second)[-1], "interest": amounts_in(third)[-1]}
            for first, second, third, group in trade_blocks(pages)]


def parse_cd_maturities(pages):
    """Section V-P -> principal returned by each CD that matured."""
    return [{"cusip": first.split()[0], "issuer": issuer_in(first),
             "amount": amounts_in(last)[3]}  # face, remaining discount, book, principal, gain/loss
            for first, _, _, last in trade_blocks(pages) if "Certificates of Dep" in last]


def issuer_in(line):
    """The issuer name between the CUSIP and the first number, e.g. '00000AAA1 MAPLE STREET BANK $931.51'."""
    return re.match(r"\S+ (.+?) \(?[$\d]", line).group(1)
