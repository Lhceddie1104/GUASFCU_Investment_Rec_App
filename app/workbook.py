"""Write the detail workbook: every check and entry, with where each number came from.

The rec in the credit union's own format is in old_format.py.

Three tabs:
    Cover Page          report balances compared to the GL, and anything that needs attention
    Journal Entries     the entries to post, and the settlement write-off
    Reportfolio Report  the report's numbers, in the same cells as the old rec's Entries tab

The amounts are live formulas that point back at the Reportfolio Report tab, so a reviewer can
click any number and see where it came from. Each formula is saved with its value.
"""

from io import BytesIO

import xlsxwriter

from app.journal_entries import as_number
from app.reconcile import PENNY, ROUNDING
from app.reportfolio import FIELD_GRID, TOTAL

REPORT_TAB = "Reportfolio Report"

# Where each security group and column sits on the Reportfolio Report tab (same as the old rec)
GROUP_ROWS = {"US Treasury Notes & Bonds": 16, "MBS - Fixed Rate": 22, "Muni Taxable - Fixed Rate": 28,
              "Corporate Bonds - Fixed Rate": 34, "Agency Notes/Bonds - FR": 40,
              "Certificates of Deposit - FR": 46, "CMOs - Fixed Rate": 52}
VERIFY_ROW, TOTAL_ROW, NEW_GROUPS_ROW = 60, 67, 75
SHEET_COLUMNS = {"c1": "C", "c2": "D", "cntA": "E", "c3": "F", "cntB": "G", "c4": "H", "c5": "I", "c6": "K"}
FIELD_POSITIONS = {field: (row, SHEET_COLUMNS[column])
                   for row, line in enumerate(FIELD_GRID) for column, field in line.items()}


def build_workbook(rec):
    """Return the Excel file for a Reconciliation, as bytes."""
    output = BytesIO()
    book = xlsxwriter.Workbook(output)
    book.set_calc_mode("auto")
    styles = make_styles(book)
    rows = group_rows(rec.report)
    write_cover_page(book.add_worksheet("Cover Page"), styles, rec, rows)
    write_entries(book.add_worksheet("Journal Entries"), styles, rec, rows)
    write_report(book.add_worksheet(REPORT_TAB), styles, rec.report, rows)
    for sheet in book.worksheets():
        sheet.hide_gridlines(2)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
    book.close()
    return output.getvalue()


def make_styles(book):
    """Cell formats used on every tab."""
    heading = {"bold": True, "bg_color": "#DCE6EC", "bottom": 1, "valign": "vcenter"}
    money = '#,##0.00_);(#,##0.00);"-"_)'
    return {name: book.add_format({"font_name": "Arial", "font_size": 10, **options}) for name, options in {
        "text": {}, "bold": {"bold": True}, "note": {"font_color": "#5B6770"},
        "title": {"bold": True, "font_size": 14, "font_color": "#041E42"},
        "account": {"align": "center"},
        "money": {"num_format": money},
        "total": {"num_format": money, "bold": True, "top": 1, "bottom": 6},
        "input": {"num_format": money, "bg_color": "#FFF8DC", "border": 1, "border_color": "#B8B8B8"},
        "indent": {"indent": 1},
        "left heading": heading,
        "center heading": {**heading, "align": "center"},
        "right heading": {**heading, "align": "right"},
        "indent heading": {**heading, "indent": 1},
    }.items()}


def group_rows(report):
    """The first row of each group's block. Groups the old rec never had go at the bottom."""
    new_groups = [group for group in report.groups if group not in GROUP_ROWS]
    return {**GROUP_ROWS, **{group: NEW_GROUPS_ROW + 6 * i for i, group in enumerate(new_groups)}}


def cell_for(group, field, rows):
    """The cell on the Reportfolio Report tab that holds a field, e.g. 'K23'."""
    row, column = FIELD_POSITIONS[field]
    return f"{column}{rows[group] + row}"


def write_table_header(sheet, styles, row, labels):
    """Write a row of column headings, each lined up with the cells below it."""
    alignment = {"GL": "center", "Debit GL": "center", "Credit GL": "center",
                 "Status": "indent", "Where it is in the report": "indent"}
    for column, label in enumerate(labels):
        is_amount = label.endswith(("balance", "Difference", "Amount"))
        style = "right" if is_amount else alignment.get(label, "left")
        sheet.write(row, column, label, styles[f"{style} heading"])


def write_cover_page(sheet, styles, rec, rows):
    """Report balances against GL balances, CDs included, then the list of things to look at."""
    sheet.set_column("A:A", 18)
    sheet.set_column("B:B", 40)
    sheet.set_column("C:C", 11)
    sheet.set_column("D:F", 17)
    sheet.set_column("G:G", 16)
    sheet.write("A1", f"Investment reconciliation, {rec.report.date:%B %Y}", styles["title"])
    sheet.write("A2", f"{rec.checks_passed} of {len(rec.checks)} report checks pass. "
                      "Yellow cells are for Wisdom balances; type one in if its export was not uploaded.",
                styles["note"])
    write_table_header(sheet, styles, 3, ["Class", "Balance", "GL", "Report balance", "Wisdom balance",
                                          "Difference", "Status"])
    row = 4
    for line in rec.gl_lines + rec.cd_lines:
        n = row + 1  # Excel counts rows from 1
        cells = [f"{'+' if sign > 0 else '-'}'{REPORT_TAB}'!{cell_for(group, field, rows)}"
                 for sign, group, field in line.cells]
        sheet.write(row, 0, line.asset_class, styles["text"])
        sheet.write(row, 1, line.name, styles["text"])
        sheet.write(row, 2, as_number(line.account), styles["account"])
        if cells:
            sheet.write_formula(row, 3, "=" + "".join(cells).lstrip("+"), styles["money"], line.report_balance)
        else:
            sheet.write(row, 3, line.report_balance, styles["money"])
        if line.gl_balance is None:
            sheet.write_blank(row, 4, None, styles["input"])
        else:
            sheet.write(row, 4, line.gl_balance, styles["input"])
        sheet.write_formula(row, 5, f'=IF(E{n}="","",ROUND(D{n}-E{n},2))', styles["money"],
                            "" if line.difference is None else line.difference)
        sheet.write_formula(row, 6, f'=IF(E{n}="","Enter balance",IF(ABS(F{n})<={PENNY},"Ties",'
                                    f'IF(ABS(F{n})<={ROUNDING},"Rounding","Review")))', styles["indent"],
                            "Enter balance" if line.gl_balance is None else line.status)
        row += 1
    sheet.freeze_panes(4, 0)

    sheet.write(row + 1, 0, "Needs attention", styles["bold"])
    for i, note in enumerate(rec.attention or ["Nothing this month."]):
        sheet.write(row + 2 + i, 0, note, styles["text"])


def write_entries(sheet, styles, rec, rows):
    """The entries to post, then the settlement write-off."""
    sheet.set_column("A:A", 15)
    sheet.set_column("B:C", 21)
    sheet.set_column("D:E", 12)
    sheet.set_column("F:F", 16)
    sheet.set_column("G:G", 34)
    sheet.set_column("H:I", 16)
    sheet.write("A1", f"Journal entries, {rec.report.date:%B %Y}", styles["title"])
    sheet.write("A2", f"Date every entry {rec.report.date:%m/%d/%Y}. To leave a payment out of the settlement "
                      "figure, change column H to In transit.", styles["note"])
    write_table_header(sheet, styles, 3, ["Batch", "Entry", "Class or CD", "Debit GL", "Credit GL", "Amount",
                                          "Where it is in the report", "In settlement?", "In the GL?"])
    row = 4
    for entry in rec.entries:
        for column, value in enumerate([entry.batch, entry.kind, entry.asset_class,
                                        as_number(entry.debit), as_number(entry.credit)]):
            sheet.write(row, column, value, styles["account" if column > 2 else "text"])
        if entry.cells:
            cells = "+".join(f"'{REPORT_TAB}'!{cell_for(group, field, rows)}" for group, field in entry.cells)
            sheet.write_formula(row, 5, f"=ABS({cells})", styles["money"], entry.amount)
        else:
            sheet.write(row, 5, entry.amount, styles["money"])
        sheet.write(row, 6, entry.source, styles["indent"])
        if entry.batch == "Settlement":
            sheet.write(row, 7, "In transit" if entry.in_transit else "Yes", styles["text"])
        sheet.write(row, 8, entry.posted, styles["text"])
        row += 1
    sheet.freeze_panes(4, 0)
    write_settlement(sheet, styles, rec, first=5, last=row, row=row + 2)


def write_settlement(sheet, styles, rec, first, last, row):
    """Compare finance's settlement figure to our entries and work out the write-off entry."""
    settlement, write_off = as_number(rec.config["settlement"]), as_number(rec.config["write_off"])
    difference = rec.settlement_difference
    figure_cell, net_cell, difference_cell = f"F{row + 2}", f"F{row + 3}", f"F{row + 4}"

    def total(column):
        return (f'SUMIFS(F{first}:F{last},{column}{first}:{column}{last},{settlement},'
                f'H{first}:H{last},"Yes")')

    sheet.write(row, 0, "Settlement check", styles["bold"])
    sheet.write(row + 1, 0, "Settlement rec figure from finance", styles["text"])
    if rec.settlement_figure is None:
        sheet.write_blank(row + 1, 5, None, styles["input"])
    else:
        sheet.write(row + 1, 5, rec.settlement_figure, styles["input"])
    sheet.write(row + 2, 0, f"Net of the entries above in GL {settlement}", styles["text"])
    sheet.write_formula(row + 2, 5, f"=ROUND({total('D')}-{total('E')},2)", styles["money"], rec.settlement_net)
    sheet.write(row + 3, 0, "Difference to write off", styles["bold"])
    sheet.write_formula(row + 3, 5, f'=IF({figure_cell}="","",ROUND({figure_cell}-{net_cell},2))', styles["total"],
                        "" if difference is None else difference)
    over = difference is not None and difference < 0
    sheet.write_formula(row + 3, 3, f'=IF({difference_cell}="","",IF({difference_cell}<0,{write_off},{settlement}))',
                        styles["account"], "" if difference is None else (write_off if over else settlement))
    sheet.write_formula(row + 3, 4, f'=IF({difference_cell}="","",IF({difference_cell}<0,{settlement},{write_off}))',
                        styles["account"], "" if difference is None else (settlement if over else write_off))
    sheet.write(row + 3, 6, f"More than {ROUNDING:.2f} is not rounding. Find the cause first.", styles["note"])


def write_report(sheet, styles, report, rows):
    """Section I-E in the old rec's layout, then the CD interest list."""
    sheet.set_column("A:A", 5)
    sheet.set_column("B:B", 30)
    sheet.set_column("C:K", 20)
    sheet.set_column("J:J", 2)
    sheet.set_column("M:M", 32)
    sheet.set_column("N:O", 14)
    sheet.write("A1", "Reportfolio Section I-E, Portfolio Activity Summary by Security Group", styles["title"])
    sheet.write("A2", f"As of {report.date:%m/%d/%Y}. Same cells as the Entries tab of the old rec.", styles["note"])
    for field, (line, column) in FIELD_POSITIONS.items():
        sheet.write(f"{column}{10 + line}", field, styles["right heading"])

    sheet.write(f"B{VERIFY_ROW}", "Verify: sum of the groups", styles["bold"])
    for group, top in [*rows.items(), (TOTAL, TOTAL_ROW)]:
        sheet.write(f"B{top + 1}", group, styles["bold"])
        for field, (line, column) in FIELD_POSITIONS.items():
            value = report.activity.get(group, {}).get(field, 0)
            sheet.write(f"{column}{top + line}", value, styles["text" if "Count" in field else "money"])
    for field, (line, column) in FIELD_POSITIONS.items():
        cells = "+".join(f"{column}{top + line}" for top in rows.values())
        value = round(sum(report.activity[group][field] for group in report.groups), 2)
        sheet.write_formula(f"{column}{VERIFY_ROW + line}", f"={cells}",
                            styles["text" if "Count" in field else "money"], value)

    for column, label in zip("MNO", ["CD interest paid (IV-H)", "CUSIP", "Amount"]):
        sheet.write(f"{column}15", label, styles["right heading" if label == "Amount" else "left heading"])
    for row, coupon in enumerate(report.cd_coupons, start=16):
        sheet.write(f"M{row}", coupon["issuer"], styles["text"])
        sheet.write(f"N{row}", coupon["cusip"], styles["text"])
        sheet.write(f"O{row}", coupon["amount"], styles["money"])
