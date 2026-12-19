"""Save an openpyxl workbook with a value stored beside every formula.

openpyxl writes formulas without their results. Excel fills them in when it opens the file, but
email previews, Finder and Excel's Protected View don't calculate, so they would show blanks.
This works out the formulas the rec uses: + and -, SUM, ABS, ROUND and IF(x="","",y).
"""

import re
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl.utils import range_boundaries

REFERENCE = re.compile(r"(?:(\w+)!)?([A-Z]{1,2}\d+(?::[A-Z]{1,2}\d+)?)")
FORMULA_CELL = re.compile(r'<c r="([A-Z]+\d+)"([^>]*)><f>(.*?)</f><v\s*/?>(?:</v>)?</c>')


class Blank(float):
    """An empty cell: counts as zero in sums, but only equals another empty cell."""
    __hash__ = float.__hash__

    def __eq__(self, other):
        return isinstance(other, Blank)


def value_of(book, sheet_name, cell):
    """The number in a cell, working out its formula if it has one."""
    content = book[sheet_name][cell].value
    if content is None:
        return Blank()
    if not (isinstance(content, str) and content.startswith("=")):
        return content
    references = []

    def look_up(match):
        """Swap a reference for a variable holding its value, or a list of values for a range."""
        name, reference = match.group(1) or sheet_name, match.group(2)
        references.append([value_of(book, name, part) for part in cells_in(reference)] if ":" in reference
                          else value_of(book, name, reference))
        return f"refs[{len(references) - 1}]"

    expression = REFERENCE.sub(look_up, content[1:]).replace('=""', "==blank").replace('""', "blank")
    functions = {"SUM": sum, "ABS": abs, "ROUND": round, "IF": lambda test, yes, no: yes if test else no}
    # The formulas come from our own template, never from an upload
    return eval(expression, {"__builtins__": {}}, {**functions, "refs": references, "blank": Blank()})


def cells_in(reference):
    """'T25:T27' -> ['T25', 'T26', 'T27']. The rec only sums down a single column."""
    _, first, _, last = range_boundaries(reference)
    column = re.match("[A-Z]+", reference).group()
    return [f"{column}{row}" for row in range(first, last + 1)]


def save_with_values(book):
    """The finished Excel file, as bytes."""
    book.calculation.fullCalcOnLoad = True
    plain, finished = BytesIO(), BytesIO()
    book.save(plain)
    sheets = {f"xl/worksheets/sheet{number}.xml": name for number, name in enumerate(book.sheetnames, start=1)}

    with ZipFile(plain) as source, ZipFile(finished, "w", ZIP_DEFLATED) as target:
        for item in source.namelist():
            content = source.read(item)
            if item in sheets:
                content = add_values(content.decode(), book, sheets[item]).encode()
            target.writestr(item, content)
    return finished.getvalue()


def add_values(xml, book, sheet_name):
    """Fill in the empty <v> tag that openpyxl leaves after each formula."""
    def fill(match):
        cell, attributes, formula = match.groups()
        value = value_of(book, sheet_name, cell)
        if isinstance(value, Blank):
            return f'<c r="{cell}"{attributes} t="str"><f>{formula}</f><v></v></c>'
        return f'<c r="{cell}"{attributes}><f>{formula}</f><v>{round(value, 10)}</v></c>'
    return FORMULA_CELL.sub(fill, xml)
