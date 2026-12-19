"""Turning the report into journal entries."""

from app.journal_entries import build_entries, find_problems, settlement_net


def find(entries, kind, asset_class):
    """The one entry of this kind, as (debit, credit, amount)."""
    [entry] = [e for e in entries if (e.kind, e.asset_class) == (kind, asset_class)]
    return entry.debit, entry.credit, entry.amount


def test_entries_add_up_the_groups_in_a_class(report, config):
    entries = build_entries(report, config)
    # Pass-Thrus = MBS 14,210.48 + CMOs 3,305.17
    assert find(entries, "Principal Paydown", "Pass-Thrus") == ("100100", "200100", 17515.65)


def test_amortization_and_accretion_go_opposite_ways(report, config):
    entries = build_entries(report, config)
    assert find(entries, "Amortization", "Pass-Thrus") == ("410100", "200100", 351.37)
    assert find(entries, "Accretion", "Pass-Thrus") == ("200100", "410100", 22.40)


def test_market_loss_flips_the_entry(report, config):
    entries = build_entries(report, config)
    assert find(entries, "Market Gain/Loss", "Pass-Thrus") == ("200120", "300120", 2916.19)  # a gain
    assert find(entries, "Market Gain/Loss", "Agencies") == ("300320", "200320", 1420.60)    # a loss


def test_each_cd_uses_its_own_accounts(report, config):
    entries = build_entries(report, config)
    assert find(entries, "CD Interest", "Harbor Point CU") == ("100100", "220200", 484.93)
    assert find(entries, "CD Maturities", "Maple Street Bank") == ("100100", "210100", 100000)
    assert find(entries, "CD Purchases", "Cedar Valley Bank") == ("210300", "100100", 150000)


def test_amounts_are_positive_and_zero_entries_are_left_out(report, config):
    entries = build_entries(report, config)
    assert all(entry.amount > 0 for entry in entries)
    assert not [entry for entry in entries if entry.asset_class in ("Munis", "Corporate Bonds")]


def test_settlement_net_leaves_out_cash_in_transit(report, config):
    settlement = config["settlement"]
    everything = settlement_net(build_entries(report, config), settlement)
    without_agencies = settlement_net(build_entries(report, config, interest_in_transit=True), settlement)
    assert everything == -126051.12
    assert round(everything - without_agencies, 2) == 1875.00  # the Treasury interest


def test_settlement_net_leaves_out_cd_trades_already_posted(report, config):
    entries = build_entries(report, config, cd_trades_posted=True)
    assert settlement_net(entries, config["settlement"]) == -76051.12  # 150,000 bought and 100,000 matured
    assert find(entries, "CD Purchases", "Cedar Valley Bank")[2] == 150000  # still listed


def test_find_problems_is_empty_for_a_normal_month(report, config):
    assert find_problems(report, config) == []


def test_find_problems_reports_what_the_rules_do_not_cover(report, config):
    report.activity["Floating Rate Notes"] = dict(report.activity["CMOs - Fixed Rate"])
    report.activity["MBS - Fixed Rate"]["Sales"] = 5000
    del config["cds"]["00000AAA1"]
    problems = find_problems(report, config)
    assert len(problems) == 3
    assert "Floating Rate Notes has no GL accounts" in problems[1]
    assert "MBS - Fixed Rate has 5,000.00 in Sales" in problems[0]
    assert "CD 00000AAA1 (MAPLE STREET BANK) has no GL accounts yet" in problems[2]
