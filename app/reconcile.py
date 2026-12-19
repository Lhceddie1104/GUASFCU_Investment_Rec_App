"""Run the whole reconciliation: check the report, build the entries, compare them to the GL."""

from dataclasses import dataclass, field

from app.journal_entries import SETTLEMENT, build_entries, find_problems, new_cds, settlement_net
from app.reportfolio import CD_GROUP, FIELDS, TOTAL

PENNY = 0.02       # the report's own totals can be off by a cent from rounding
ROUNDING = 1.00    # differences up to this much are treated as rounding


@dataclass
class Check:
    """Two numbers that should match."""
    name: str
    expected: float
    actual: float

    @property
    def difference(self):
        return round(self.actual - self.expected, 2)

    @property
    def ok(self):
        return abs(self.difference) <= PENNY


@dataclass
class GLLine:
    """One row of the cover page: what the report says a GL balance should be, and what it is."""
    asset_class: str
    name: str
    account: str
    report_balance: float
    cells: list                       # [(sign, group, field)] behind report_balance, for Excel formulas
    gl_balance: float = None          # None until that account's export is uploaded
    note: str = ""                    # for CDs: when it matures, or that it has

    @property
    def difference(self):
        return None if self.gl_balance is None else round(self.report_balance - self.gl_balance, 2)

    @property
    def status(self):
        if self.difference is None:
            return "No export"
        if abs(self.difference) <= PENNY:
            return "Ties"
        return "Rounding" if abs(self.difference) <= ROUNDING else "Review"


@dataclass
class Reconciliation:
    """Everything the results page and the Excel workbook show."""
    report: object
    config: dict
    entries: list
    checks: list
    gl_lines: list
    cd_lines: list                    # the same comparison for each CD's two accounts
    problems: list
    unexplained: list = field(default_factory=list)   # [(GLAccount, Posting)] with no matching entry
    has_exports: bool = False
    settlement_figure: float = None                   # from finance's settlement rec, if given

    @property
    def settlement_net(self):
        return settlement_net(self.entries, self.config["settlement"])

    @property
    def settlement_difference(self):
        """Finance's settlement figure less our entries. A few cents is normal and gets written off."""
        return None if self.settlement_figure is None else round(self.settlement_figure - self.settlement_net, 2)

    @property
    def new_cds(self):
        return new_cds(self.report, self.config)

    @property
    def checks_passed(self):
        return sum(check.ok for check in self.checks)

    @property
    def attention(self):
        """Everything someone should look at, in plain words. Empty when the month is clean."""
        items = [f"Report check failed: {check.name}. Expected {check.expected:,.2f}, got {check.actual:,.2f}."
                 for check in self.checks if not check.ok]
        items += self.problems
        items += [f"{entry.kind}, {entry.asset_class}: {entry.amount:,.2f} was not found in the GL. It may not be "
                  "posted yet, or it was posted for a different amount." for entry in self.entries
                  if entry.posted == "Not found"]
        items += [f"GL {account.number} has a {'debit' if posting.amount > 0 else 'credit'} of "
                  f"{abs(posting.amount):,.2f} on {posting.date:%m/%d/%Y} that matches no entry: "
                  f"{posting.description}." for account, posting in self.unexplained]
        items += [f"{line.asset_class}, {line.name.lower()} (GL {line.account}): the report and the GL differ by "
                  f"{line.difference:,.2f}." for line in self.gl_lines + self.cd_lines if line.status == "Review"]
        if abs(self.settlement_difference or 0) > ROUNDING:
            items.append(f"The settlement figure differs from the entries by {self.settlement_difference:,.2f}. "
                         "That is too much to write off as rounding.")
        return items


# Cover page rows: (name, account, {report field: sign}). Income and equity carry credit (negative) balances.
COVER_ROWS = [
    ("Book value", "book_value", {"Book Value": 1}),
    ("Interest receivable", "interest_receivable", {"Accrued Int EOM": 1}),
    ("Interest income, year to date", "interest_income", {"Accrued Int YTD": -1}),
    ("Amortization and accretion, year to date", "amortization", {"Accret YTD": -1, "Amort YTD": -1}),
    ("Market gain/loss, asset side", "unrealized_asset", {"Market Gain/Loss": 1}),
    ("Market gain/loss, equity side", "unrealized_equity", {"Market Gain/Loss": -1}),
]


def reconcile(report, config, gl_accounts=(), settlement_figure=None, **left_out):
    """Run every step for one month and return a Reconciliation. For left_out, see build_entries."""
    accounts = {account.number: account for account in gl_accounts}
    entries = build_entries(report, config, **left_out)
    problems = find_problems(report, config)
    for account in gl_accounts:
        if not account.start <= report.date <= account.end:
            problems.append(f"The export for GL {account.number} does not cover {report.date:%m/%d/%Y}. "
                            "Export it again through month-end.")
    return Reconciliation(
        report=report,
        config=config,
        entries=entries,
        checks=check_report(report),
        gl_lines=compare_to_gl(report, config, accounts),
        cd_lines=compare_cds_to_gl(report, config, accounts),
        problems=problems,
        unexplained=match_postings(entries, accounts, config, report.date),
        has_exports=bool(accounts),
        settlement_figure=settlement_figure,
    )


def check_report(report):
    """Prove the PDF was read correctly, using the report's own totals."""
    total = report.activity[TOTAL]
    checks = [Check(f"{name}: groups add up to Total Portfolio", total[name],
                    sum(report.activity[group][name] for group in report.groups))
              for name in FIELDS if name != "Purchases Count"]  # printed blank on the total row

    cds = report.activity.get(CD_GROUP, dict.fromkeys(FIELDS, 0.0))
    coupons = add_up(report.cd_coupons)
    checks += [
        Check("CD par values agree with Section I-E", cds["Par Value"], sum(cd["par"] for cd in report.cds)),
        Check("CD accrued interest agrees with Section I-E", cds["Accrued Int EOM"],
              sum(cd["accrued"] for cd in report.cds)),
        Check("CD interest adds up to the Section IV-H total", report.cd_coupon_total, coupons),
        Check("CD interest agrees with Section I-E", cds["Int Payment MTD"], coupons),
        Check("CD maturities agree with Section I-E", cds["Matured"], add_up(report.cd_maturities)),
        Check("CD purchases agree with Section I-E", cds["Purchases"], add_up(report.cd_purchases)),
        Check("Interest bought adds up to the Section IV-E total", report.interest_bought[TOTAL],
              sum(amount for group, amount in report.interest_bought.items() if group != TOTAL)),
    ]
    return checks


def add_up(trades):
    return round(sum(trade["amount"] for trade in trades), 2)


def compare_to_gl(report, config, accounts):
    """Compare the report's month-end balances to the GL, one row per account."""
    lines = []
    for class_name, gl in config["classes"].items():
        groups = [group for group in gl["groups"] if group in report.activity]
        for name, account, fields in COVER_ROWS:
            cells = [(sign, group, name_) for group in groups for name_, sign in fields.items()]
            balance = round(sum(sign * report.activity[group][name_] for sign, group, name_ in cells), 2) + 0.0
            number = gl[account]
            exported = accounts.get(number)
            if groups or exported:
                lines.append(GLLine(class_name, name, number, balance, cells,
                                    exported.balance_on(report.date) if exported else None))
    return lines


def compare_cds_to_gl(report, config, accounts):
    """Compare each CD's principal and interest accounts to the report.

    A CD that has matured should have nothing left in either account, so it is expected to be
    zero for as long as it stays in the account map.
    """
    held = {cd["cusip"]: cd for cd in report.cds}
    lines = []
    for cusip, gl in config["cds"].items():
        cd = held.get(cusip, {"par": 0.0, "accrued": 0.0})
        note = f"Matures {cd['matures']}" if cd["par"] else "Matured or sold, should be zero"
        for name, account, balance in [("Principal", gl["principal"], cd["par"]),
                                       ("Interest receivable", gl["interest"], cd["accrued"])]:
            exported = accounts.get(account)
            lines.append(GLLine(gl["name"], name, account, balance, [],
                                exported.balance_on(report.date) if exported else None, note))
    return lines


def match_postings(entries, accounts, config, day):
    """Look for each entry in the exported accounts, and return the postings no entry explains.

    Each posting can only match once, so an entry that was posted twice leaves one unexplained.
    """
    # Newest first, so month-end postings match before corrections made earlier in the month
    open_postings = {number: account.postings_in_month(day)[::-1] for number, account in accounts.items()}

    settlement = config["settlement"]
    cash_sides = match_cash_sides(entries, open_postings.get(settlement), settlement)
    for entry, cash_side in zip(entries, cash_sides):
        sides = [cash_side if number == settlement else take_posting(open_postings.get(number), amount)
                 for number, amount in [(entry.debit, entry.amount), (entry.credit, -entry.amount)]]
        if False in sides:
            entry.posted = "Not found"
        elif None not in sides:
            entry.posted = "Posted"
        elif True in sides:
            entry.posted = "One side found"  # the other account's export wasn't uploaded

    # Left out: the settlement account, which also carries deposits, wires and fees, and the CD
    # interest accounts, where finance posts its own monthly accrual
    investment_accounts = {gl[account] for gl in config["classes"].values() for _, account, _ in COVER_ROWS}
    investment_accounts |= {cd["principal"] for cd in config["cds"].values()}
    return [(accounts[number], posting) for number in open_postings if number in investment_accounts
            for posting in drop_reversals(open_postings[number])]


def match_cash_sides(entries, postings, settlement):
    """Look for each entry's settlement side. Returns a result for every entry, in order.

    CDs of the same kind are sometimes posted one by one and sometimes as a single total, so look
    for all of the separate amounts first, then for the total.
    """
    found = {}
    for kind in dict.fromkeys(entry.kind for entry in entries if entry.batch == SETTLEMENT):
        group = [i for i, entry in enumerate(entries) if entry.kind == kind]
        amounts = [entries[i].amount if entries[i].debit == settlement else -entries[i].amount for i in group]
        trial = list(postings or [])
        if kind.startswith("CD") and not all([take_posting(trial, amount) for amount in amounts]) \
                and take_posting(postings, round(sum(amounts), 2)):
            found.update(dict.fromkeys(group, True))
        else:
            found.update({i: take_posting(postings, amount) for i, amount in zip(group, amounts)})
    return [found.get(i) for i in range(len(entries))]


def take_posting(postings, amount):
    """Remove one posting of this amount from the list. True if found, None if there is no list to search."""
    if postings is None:
        return None
    for posting in postings:
        if posting.amount == amount:
            postings.remove(posting)
            return True
    return False


def drop_reversals(postings):
    """Leave out pairs of postings that cancel each other, such as an entry and its reversal."""
    left = []
    for posting in postings:
        if not take_posting(left, -posting.amount):
            left.append(posting)
    return left
