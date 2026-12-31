"""Writes the Excel file: one row for each invoice, one for each line, and the files that were not read."""

import io
from datetime import date

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.checks import NAMES
from app.reading import FIELDS, MONEY, decimal

HEAD, ASK = PatternFill("solid", fgColor="22252B"), PatternFill("solid", fgColor="FFE14D")


def place_name(place: str) -> str:
    if place.startswith("line-"):
        return f"Line {int(place[5:]) + 1}"
    return {**NAMES, "repeat": "Repeated invoice", "lines": "Lines"}[place]


def build(invoices: list[dict], not_read: list[dict]) -> bytes:
    """Yellow cells were unclear and have not been confirmed by a person."""
    book = Workbook()
    book.remove(book.active)

    def sheet(title: str, heads: list[str], widths: list[int]):
        ws = book.create_sheet(title)
        ws.append(heads)
        for cell in ws[1]:
            cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = width
        ws.freeze_panes = "A2"
        return ws

    def put(ws, row: int, column: int, value, kind: str = "text", problem: str = ""):
        if kind == "money":
            value = decimal(value)
        elif kind == "date" and value:
            try:
                value = date.fromisoformat(value)
            except ValueError:
                kind = "text"
        cell = ws.cell(row, column, None if value == "" else value)
        if isinstance(value, str) and value:
            cell.data_type = "s"  # text from a PDF must never run as a formula
        cell.alignment = Alignment(vertical="top", wrap_text=kind == "text")
        if kind == "money":
            cell.number_format = "#,##0.00"
        elif kind == "date":
            cell.number_format = "dd/mm/yyyy"
        if problem:
            cell.fill, cell.comment = ASK, Comment(problem, "Isla PDF to Excel")

    one = sheet("Invoices", ["File", *(NAMES[f] for f in FIELDS), "Changed by a person", "Confirmed by a person", "Note"], [26, 28, 15, 18, 13, 13, 10, 13, 12, 12, 14, 28, 28, 40])
    two = sheet("Lines", ["File", "Invoice number", "Description", "Quantity", "Unit price", "Total"], [26, 18, 48, 11, 13, 14])
    for r, invoice in enumerate(invoices, 2):
        fields, problems, sure = invoice["fields"], invoice["problems"], invoice["confirmed"]
        put(one, r, 1, invoice["file"], problem="" if "repeat" in sure else problems.get("repeat", ""))
        for c, name in enumerate(FIELDS, 2):
            put(one, r, c, fields.get(name, ""), "money" if name in MONEY else "date" if name in ("date", "due") else "text", "" if name in sure else problems.get(name, ""))
        put(one, r, len(FIELDS) + 2, ", ".join(place_name(k) for k in invoice["changed"]))
        put(one, r, len(FIELDS) + 3, ", ".join(place_name(k) for k in sure))
        put(one, r, len(FIELDS) + 4, ". ".join(problems[k] for k in sure if k in problems))
        for i, line in enumerate(invoice["lines"]):
            row, problem = two.max_row + 1, "" if f"line-{i}" in sure else problems.get(f"line-{i}", "")
            put(two, row, 1, invoice["file"])
            put(two, row, 2, fields.get("number", ""))
            put(two, row, 3, line.get("description", ""))
            quantity = decimal(line.get("quantity", ""))
            put(two, row, 4, quantity, "number")
            put(two, row, 5, line.get("price", ""), "money")
            put(two, row, 6, line.get("total", ""), "money", problem)
    if not_read:
        three = sheet("Not read", ["File", "Why"], [34, 90])
        for r, item in enumerate(not_read, 2):
            put(three, r, 1, item["file"])
            put(three, r, 2, item["why"])
    for ws in book:
        if ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
