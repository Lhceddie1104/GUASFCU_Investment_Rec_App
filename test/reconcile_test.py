"""Checking the report against itself and against the GL."""

from datetime import date

from app.reconcile import drop_reversals, reconcile
from app.wisdom import Posting


def test_every_report_check_passes_on_the_sample(report, config):
    rec = reconcile(report, config)
    assert rec.checks_passed == len(rec.checks) == 43
    assert rec.attention == []


def test_a_misread_number_fails_a_check(report, config):
    report.activity["MBS - Fixed Rate"]["Book Value"] += 100
    rec = reconcile(report, config)
    assert [check.name for check in rec.checks if not check.ok] == ["Book Value: groups add up to Total Portfolio"]
    assert "Report check failed" in rec.attention[0]


def test_a_missed_cd_fails_the_cd_checks(report, config):
    report.cds.pop(1)
    rec = reconcile(report, config)
    assert len(rec.checks) - rec.checks_passed == 4  # par value, accrued interest, and both coupon checks


def test_the_planted_posting_mistake_is_caught(report, config, gl_accounts):
    """The sample GL has Agencies accretion posted as 148.25 instead of 184.25."""
    rec = reconcile(report, config, gl_accounts)
    assert [(e.kind, e.amount) for e in rec.entries if e.posted == "Not found"] == [("Accretion", 184.25)]
    assert sorted((account.number, posting.amount) for account, posting in rec.unexplained) == [
        ("200300", 148.25), ("410300", -148.25)]
    assert {line.account: line.difference for line in rec.gl_lines if line.status == "Review"} == {
        "200300": 36.00, "410300": -36.00}


def test_an_entry_posted_twice_is_reported(report, config, gl_accounts):
    [income] = [account for account in gl_accounts if account.number == "400100"]
    income.postings.append(income.postings[0])
    rec = reconcile(report, config, gl_accounts)
    assert ("400100", -2219.02) in [(account.number, posting.amount) for account, posting in rec.unexplained]


def post_cds_as_a_total(account, kind):
    """Replace a kind of CD posting with one posting for the total."""
    separate = [posting for posting in account.postings if posting.description.startswith(kind)]
    total = round(sum(posting.amount for posting in separate), 2)
    account.postings = [posting for posting in account.postings if posting not in separate]
    account.postings.append(Posting(date(2026, 3, 31), "", f"{kind} total", total))


def test_cd_interest_posted_as_one_total_is_found(report, config, gl_accounts):
    [settlement] = [account for account in gl_accounts if account.number == "100100"]
    post_cds_as_a_total(settlement, "CD Interest")
    rec = reconcile(report, config, gl_accounts)
    assert [entry.posted for entry in rec.entries if entry.kind == "CD Interest"] == ["Posted", "Posted"]


def test_an_unrelated_amount_does_not_stand_in_for_one_cd(report, config, gl_accounts):
    """Two CDs of 150,000 posted as 300,000, in a month with an unrelated 150,000 withdrawal."""
    report.purchases.append({**report.purchases[-1], "cusip": "00000AAA1"})
    [settlement] = [account for account in gl_accounts if account.number == "100100"]
    settlement.postings = [Posting(date(2026, 3, 4), "", "Returned deposit", -150000.0),
                           Posting(date(2026, 3, 23), "", "CD funding", -300000.0)]
    rec = reconcile(report, config, [settlement])
    assert [e.posted for e in rec.entries if e.kind == "CD Purchases"] == ["One side found", "One side found"]
    settlement.postings.pop()
    rec = reconcile(report, config, [settlement])
    assert "Not found" in [e.posted for e in rec.entries if e.kind == "CD Purchases"]


def test_reversed_postings_are_not_reported():
    day = date(2026, 3, 31)
    entry, reversal, other = [Posting(day, "", "", amount) for amount in (50.0, -50.0, 7.0)]
    assert drop_reversals([entry, reversal, other]) == [other]


def test_without_exports_there_is_nothing_to_compare(report, config):
    rec = reconcile(report, config)
    assert {line.status for line in rec.gl_lines} == {"No export"}
    assert {entry.posted for entry in rec.entries} == {""}


def test_cds_tie_to_their_own_accounts(report, config, gl_accounts):
    rec = reconcile(report, config, gl_accounts)
    assert [(line.name, line.report_balance, line.status) for line in rec.cd_lines if line.account[-3:] == "200"] == [
        ("Principal", 250000.00, "Ties"), ("Interest receivable", 945.20, "Ties")]


def test_a_matured_cd_should_have_nothing_left(report, config, gl_accounts):
    """It is expected to be zero in the month it matures, and every month after while it is still listed."""
    [principal] = [account for account in gl_accounts if account.number == "210100"]
    principal.postings.clear()  # the maturity was never posted
    for cds in (report.cds, report.cds[1:]):
        report.cds = cds
        [line] = [line for line in reconcile(report, config, gl_accounts).cd_lines if line.account == "210100"]
        assert (line.report_balance, line.gl_balance, line.status) == (0, 100000, "Review")
        assert "should be zero" in line.note


def test_an_export_that_stops_before_month_end_is_reported(report, config, gl_accounts):
    gl_accounts[0].end = date(2026, 3, 15)
    rec = reconcile(report, config, gl_accounts)
    assert f"GL {gl_accounts[0].number} does not cover 03/31/2026" in rec.attention[0]


def test_settlement_difference(report, config):
    assert reconcile(report, config).settlement_difference is None
    small = reconcile(report, config, settlement_figure=-126051.09)
    assert small.settlement_difference == 0.03
    assert small.attention == []
    large = reconcile(report, config, settlement_figure=-126000.00)
    assert "too much to write off" in large.attention[0]
