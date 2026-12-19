"""Turn the report's numbers into the month's journal entries.

Entries are posted in two batches:
    "Settlement"      cash moved, so one side is the settlement account
    "Non-settlement"  accruals, amortization and market value changes
"""

from dataclasses import dataclass, field

from app.gl_config import class_of

SETTLEMENT, NON_SETTLEMENT = "Settlement", "Non-settlement"

# (entry, batch, debit account, credit account, report fields to add up)
# A negative amount swaps the debit and credit. That is how amortization (always negative
# in the report) ends up as a debit to amortization, and how a market loss flips its entry.
RULES = [
    ("Principal Paydown", SETTLEMENT, "settlement", "book_value", ["Prin Paydown"]),
    ("Purchases", SETTLEMENT, "book_value", "settlement", ["Purchases"]),
    ("Maturities", SETTLEMENT, "settlement", "book_value", ["Matured", "Calls"]),
    ("Interest Payments", SETTLEMENT, "settlement", "interest_receivable", ["Int Payment MTD"]),
    ("Int Accrual", NON_SETTLEMENT, "interest_receivable", "interest_income", ["Accrued Int MTD"]),
    ("Amortization", NON_SETTLEMENT, "book_value", "amortization", ["Amort MTD"]),
    ("Accretion", NON_SETTLEMENT, "book_value", "amortization", ["Accret MTD"]),
    ("Market Gain/Loss", NON_SETTLEMENT, "unrealized_asset", "unrealized_equity", ["Chg Unrealized G/L"]),
]


@dataclass
class Entry:
    """One journal entry: a debit and a credit for the same positive amount."""
    batch: str
    kind: str
    asset_class: str
    debit: str
    credit: str
    amount: float
    source: str                                    # where the amount is in the report
    cells: list = field(default_factory=list)      # [(group, field)] behind the amount, for Excel formulas
    left_out: str = ""                             # why it is not in the settlement figure, if it isn't
    cusip: str = ""                                # CDs only
    posted: str = ""                               # set once the GL exports are checked


def make_entry(batch, kind, asset_class, debit, credit, amount, source, cells=()):
    """Build an entry, swapping the debit and credit when the amount is negative."""
    if amount < 0:
        debit, credit = credit, debit
    return Entry(batch, kind, asset_class, debit, credit, round(abs(amount), 2), source, list(cells))


def build_entries(report, config, interest_in_transit=False, cd_trades_posted=False):
    """All of the month's entries, settlement batch first. Zero-amount entries are left out.

    Two kinds of entry can be left out of the settlement figure:
        interest_in_transit   Agencies interest that was paid at month-end but arrives next month
        cd_trades_posted      CDs bought or matured that were already posted on the day they settled
    """
    entries = [entry for name, accounts in config["classes"].items()
               for entry in class_entries(report, name, accounts, config["settlement"])]
    entries += cd_entries(report, config)
    for entry in entries:
        if interest_in_transit and entry.kind == "Interest Payments" and entry.asset_class == "Agencies":
            entry.left_out = "In transit"
        if cd_trades_posted and entry.kind in ("CD Purchases", "CD Maturities"):
            entry.left_out = "Already posted"
    return sorted((entry for entry in entries if entry.amount), key=lambda entry: entry.batch != SETTLEMENT)


def class_entries(report, name, accounts, settlement):
    """Entries for one asset class, adding up the security groups that belong to it."""
    accounts = {**accounts, "settlement": settlement}
    groups = [group for group in accounts["groups"] if group in report.activity]
    entries = []
    for kind, batch, debit, credit, fields in RULES:
        cells = [(group, name) for group in groups for name in fields]
        amount = sum(report.activity[group][name] for group, name in cells)
        source = f"Section I-E, {' + '.join(fields)}"
        entries.append(make_entry(batch, kind, name, accounts[debit], accounts[credit], amount, source, cells))

    bought = sum(report.interest_bought.get(group, 0) for group in groups)
    entries.append(make_entry(SETTLEMENT, "Interest Purchases", name, accounts["interest_receivable"],
                              settlement, bought, "Section IV-E, Int Bought"))
    return entries


def cd_entries(report, config):
    """Entries for CDs. Every CD has its own principal and interest accounts, so each gets its own line.

    They come out in the order of the account map, so the list looks the same every month.
    """
    settlement, order = config["settlement"], list(config["cds"])
    entries = []
    for kind, trades, account, source in [
        ("CD Purchases", report.cd_purchases, "principal", "Section V-O, Purch Principal"),
        ("CD Maturities", report.cd_maturities, "principal", "Section V-P, Principal"),
        ("CD Interest", report.cd_coupons, "interest", "Section IV-H, Coupon Pmt"),
    ]:
        for trade in sorted(trades, key=lambda t: order.index(t["cusip"]) if t["cusip"] in order else len(order)):
            cd = config["cds"].get(trade["cusip"], {"name": trade["issuer"]})
            debit, credit = settlement, cd.get(account, "No GL set")
            if kind == "CD Purchases":
                debit, credit = credit, debit
            entry = make_entry(SETTLEMENT, kind, cd["name"], debit, credit, trade["amount"], source)
            entry.cusip = trade["cusip"]
            entries.append(entry)
    return entries


def settlement_net(entries, settlement):
    """Net change to the settlement account from this month's entries, less any that are left out."""
    net = sum(entry.amount if entry.debit == settlement else -entry.amount
              for entry in entries if entry.batch == SETTLEMENT and not entry.left_out)
    return round(net, 2)


def find_problems(report, config):
    """Things in this month's report that the entry rules don't cover, in plain words."""
    problems = []
    for group in report.groups:
        if group != config["cd_group"] and class_of(group, config) is None:
            problems.append(f"{group} has no GL accounts set, so it has no entries. Add it to the GL account map.")
        for name in ["Sales", "Profit/(Loss) on Sale", "Profit/(Loss) on Call", "Accrual Adjust"]:
            if report.activity[group][name]:
                problems.append(f"{group} has {report.activity[group][name]:,.2f} in {name}. Post this one by hand.")
    problems += [f"CD {cd['cusip']} ({cd['issuer']}) has no GL accounts yet. Add them on the CD accounts page."
                 for cd in new_cds(report, config)]
    return problems


def new_cds(report, config):
    """CDs in the report that are not in the account map."""
    return [cd for cd in report.cds if cd["cusip"] not in config["cds"]]


def as_number(account):
    """GL numbers are stored as numbers so they can be filtered and looked up."""
    return int(account) if account.isdigit() else account
