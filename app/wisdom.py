"""Read the Detailed Trial Balance Report that Wisdom exports to Excel (one file per GL account)."""

import re
from dataclasses import dataclass
from datetime import date, datetime

import openpyxl


class ExportError(ValueError):
    """The uploaded file can't be read as a Wisdom export. The message is shown to the user."""


@dataclass
class Posting:
    """One line of a GL account. Debits are positive, credits are negative."""
    date: date
    reference: str
    description: str
    amount: float


@dataclass
class GLAccount:
    """One exported GL account and its activity for the exported date range."""
    number: str
    name: str
    start: date
    end: date
    starting_balance: float
    postings: list

    def balance_on(self, day):
        """The balance at the end of the given day."""
        return round(self.starting_balance + sum(p.amount for p in self.postings if p.date <= day), 2)

    def postings_in_month(self, day):
        """The postings dated in the same month as the given day."""
        return [p for p in self.postings if (p.date.year, p.date.month) == (day.year, day.month)]


def read_gl_export(excel_file, filename="This file"):
    """Read one export. excel_file is a path or an open binary file."""
    try:
        rows = list(openpyxl.load_workbook(excel_file).active.iter_rows(values_only=True))
        start, end = re.findall(r"\d+/\d+/\d{4}", rows[0][4])      # 'From: 1/1/2026 To: 12/9/2026'
        return GLAccount(
            number=str(rows[1][3]),
            name=str(rows[1][7]),
            start=parse_date(start),
            end=parse_date(end),
            starting_balance=float(rows[1][8].split()[-1].replace(",", "")),  # 'Starting Balance:   8,205.72'
            postings=[Posting(row[0].date(), clean(row[2]), clean(row[6]), round(row[8] + row[9], 2))
                      for row in rows[2:] if isinstance(row[0], datetime)],
        )
    except Exception as error:
        raise ExportError(f"{filename} is not a Wisdom Detailed Trial Balance export (.xlsx).") from error


def parse_date(text):
    """'12/9/2026' -> date(2026, 12, 9)"""
    return datetime.strptime(text, "%m/%d/%Y").date()


def clean(text):
    """Wisdom writes tabs as the literal text '_x0009_'; show them as spaces."""
    return " ".join(str(text or "").replace("_x0009_", " ").split())
