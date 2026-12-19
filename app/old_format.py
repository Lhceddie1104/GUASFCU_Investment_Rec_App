"""Write the rec in the credit union's own Excel format: the Cover Page and Entries tabs.

The layout, colors and formulas live in rec_template.xlsx, which is the old rec with its numbers
taken out. Where a number belongs, the template has a placeholder such as

    {report:MBS - Fixed Rate:Prin Paydown}    an amount from Section I-E
    {gl:Agencies:book_value}                  a GL number from the account map
    {wisdom:Agencies:book_value}              that account's balance in Wisdom

To change how the rec looks, edit the template in Excel and leave the placeholders in place.
"""

import re
from copy import copy
from datetime import datetime, time
from pathlib import Path

import openpyxl

from app.formula_values import save_with_values
from app.journal_entries import as_number
from app.reportfolio import COUNT_FIELDS

TEMPLATE = Path(__file__).parent / "rec_template.xlsx"
PLACEHOLDER = re.compile(r"\{([^}]+)\}")

# The lists under the entries copy their look from the CD coupon list
HEADING_ROW, FIRST_LIST_ROW = 74, 75
LIST_COLUMNS = "MNOPQRST"


def build_old_format(rec):
    """Return the Excel file for a Reconciliation, as bytes."""
    book = openpyxl.load_workbook(TEMPLATE)
    for sheet in book:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "{" in cell.value:
                    cell.value = fill_in(cell.value, rec)
    sheet = book["Entries"]
    last_row = write_coupons(sheet, rec)
    write_trades(sheet, rec, last_row + 2)
    if any(entry.left_out == "In transit" for entry in rec.entries):
        sheet["V41"] = "*This didn't arrive until the next month"
        sheet["O61"] = sheet["O61"].value + "-T41"
    return save_with_values(book)


def fill_in(text, rec):
    """Replace the placeholders in a cell. A cell that is only a placeholder keeps its number type."""
    whole = PLACEHOLDER.fullmatch(text)
    return look_up(whole.group(1), rec) if whole else PLACEHOLDER.sub(lambda m: str(look_up(m.group(1), rec)), text)


def look_up(placeholder, rec):
    """The value a placeholder stands for."""
    kind, _, rest = placeholder.partition(":")
    name, _, detail = rest.partition(":")
    report, classes = rec.report, rec.config["classes"]
    if kind == "report":
        value = report.activity.get(name, {}).get(detail, 0)
        return int(value) if detail in COUNT_FIELDS else value
    if kind == "count":
        return report.counts.get(name, 0)
    if kind == "bought":
        return round(sum(report.interest_bought.get(group, 0) for group in classes[name]["groups"]), 2)
    if kind == "gl":
        return as_number(classes[name][detail])
    if kind == "wisdom":
        return next((line.gl_balance for line in rec.gl_lines if line.account == classes[name][detail]), None)
    return {
        "date": datetime.combine(report.date, time()),
        "month": f"{report.date:%B}",
        "settlement": as_number(rec.config["settlement"]),
        "write_off": as_number(rec.config["write_off"]),
        "settlement_figure": rec.settlement_figure,
    }[kind]


def write_coupons(sheet, rec):
    """The CD coupon list and its total. Returns the row of the total."""
    coupons = [entry for entry in rec.entries if entry.kind == "CD Interest"]
    write_rows(sheet, FIRST_LIST_ROW, [cd_row(entry) for entry in coupons])
    last = FIRST_LIST_ROW + len(coupons)
    copy_style(sheet, FIRST_LIST_ROW, last + 1)
    sheet[f"R{last + 1}"] = "Total CD coupons"
    sheet[f"S{last + 1}"] = f"=ROUND(SUM(S{FIRST_LIST_ROW}:S{last}),2)"
    return last + 1


def write_trades(sheet, rec, row):
    """Below the coupons: CDs that matured, CDs bought, and other purchases. Left out when there are none."""
    month = f"{rec.report.date:%B}"
    headings = {"M": "Issuer", "N": "CUSIP", "O": "Debit GL", "P": "Credit GL", "S": "Amount"}
    for kind, title in [("CD Maturities", f"{month} CD principal at maturity - Section V-P"),
                        ("CD Purchases", f"{month} CD purchases - Section V-O")]:
        entries = [entry for entry in rec.entries if entry.kind == kind]
        if entries:
            first = write_heading(sheet, row, title, headings)
            row = write_rows(sheet, first, [cd_row(entry) for entry in entries]) + 1
            total = sheet["O61"].value  # it already counts maturities, but the old rec has no line for purchases
            if entries[0].left_out:
                sheet[f"T{first - 1}"] = "Already posted when settled"
                total += "-T37" if kind == "CD Maturities" else ""
            elif kind == "CD Purchases":
                total += f"-SUM(S{first}:S{row - 2})"
            sheet["O61"] = total

    purchases = [purchase for purchase in rec.report.purchases if purchase not in rec.report.cd_purchases]
    if purchases:
        first = write_heading(sheet, row, f"{month} purchase detail - Section V-O (GLs below apply to interest only)",
                              {"M": "Issuer", "N": "CUSIP", "O": "Interest debit", "P": "Interest credit",
                               "S": "Principal", "T": "Interest bought"})
        write_rows(sheet, first, [purchase_row(purchase, rec.config) for purchase in purchases])


def cd_row(entry):
    """One CD entry, by column."""
    return {"M": entry.asset_class, "N": entry.cusip, "O": as_number(entry.debit), "P": as_number(entry.credit),
            "S": entry.amount}


def purchase_row(purchase, config):
    """One purchase, by column. Section V-O cuts group names short, so they are matched by how they start."""
    accounts = next((accounts for accounts in config["classes"].values()
                     if any(purchase["group"].startswith(group[:15]) for group in accounts["groups"])), None)
    return {"M": purchase["issuer"], "N": purchase["cusip"],
            "O": as_number(accounts["interest_receivable"]) if accounts else "No GL set",
            "P": as_number(config["settlement"]), "S": purchase["amount"], "T": purchase["interest"]}


def write_heading(sheet, row, title, headings):
    """A list's title and column headings. Returns the first row under them."""
    sheet[f"M{row}"] = title
    sheet[f"M{row}"].font = copy(sheet[f"M{HEADING_ROW}"].font)
    copy_style(sheet, HEADING_ROW, row + 1)
    for column, heading in headings.items():
        sheet[f"{column}{row + 1}"] = heading
    return row + 2


def write_rows(sheet, row, rows):
    """Write a list. Returns the row after it."""
    for values in rows:
        copy_style(sheet, FIRST_LIST_ROW, row)
        for column, value in values.items():
            sheet[f"{column}{row}"] = value
        if "T" in values:
            sheet[f"T{row}"].number_format = sheet[f"S{FIRST_LIST_ROW}"].number_format
        row += 1
    return row


def copy_style(sheet, source, target):
    """Make one row of a list look like another."""
    for column in LIST_COLUMNS:
        sheet[f"{column}{target}"]._style = copy(sheet[f"{column}{source}"]._style)
