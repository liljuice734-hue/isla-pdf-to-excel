"""Checks that the values fit together, and lists what a person must look at."""

import re
from datetime import date
from decimal import Decimal

from app.reading import FIELDS, MONEY, decimal

NEAR = Decimal("0.05")  # suppliers round each line in different ways
NEEDED = {"supplier": "supplier", "number": "invoice number", "date": "invoice date", "total": "total"}
NAMES = {"supplier": "Supplier", "tpin": "Supplier TPIN", "number": "Invoice number", "date": "Invoice date", "due": "Due date", "currency": "Currency",
         "subtotal": "Subtotal", "discount": "Discount", "tax": "Tax", "total": "Total"}


def check(fields: dict[str, str], lines: list[dict], doubts: dict[str, str] | None = None) -> dict[str, str]:
    """{place: reason}. A place is a field name, or line-0, line-1 and so on."""
    problems = {k: v for k, v in (doubts or {}).items() if v}
    for name, label in NEEDED.items():
        if not fields.get(name):
            problems[name] = f"No {label} was found"
    money = {name: decimal(fields.get(name, "")) for name in MONEY}
    for name in MONEY:
        if fields.get(name) and money[name] is None:
            problems[name] = "This is not an amount"
    for name in ("date", "due"):
        if fields.get(name):
            try:
                date.fromisoformat(fields[name])
            except ValueError:
                problems[name] = "This is not a date"
    if fields.get("currency") and not re.fullmatch(r"[A-Z]{3}", fields["currency"]):
        problems["currency"] = "Use three letters, such as ZMW"
    if fields.get("date") and fields.get("due") and "date" not in problems and "due" not in problems and fields["due"] < fields["date"]:
        problems["due"] = "The due date is before the invoice date"

    total, sub = money["total"], money["subtotal"]
    discount, tax = money["discount"] or Decimal(0), money["tax"] or Decimal(0)
    line_totals = []
    for i, line in enumerate(lines):
        n, price, value = (decimal(line.get(k, "")) for k in ("quantity", "price", "total"))
        if value is None:
            problems[f"line-{i}"] = "This line has no total"
            continue
        line_totals.append(value)
        if n is not None and price is not None and abs(n * price - value) > NEAR:
            problems[f"line-{i}"] = f"{n:f} × {price:,.2f} is {n * price:,.2f}, not {value:,.2f}"
    added = sum(line_totals, Decimal(0))
    if total is not None:
        base = sub if sub is not None else added if line_totals else None
        if base is not None and not any(abs(total - x) <= NEAR for x in (base - discount + tax, base + tax) + ((base - discount,) if sub is None else ())):
            problems.setdefault("total", f"The other amounts add up to {base - discount + tax:,.2f}, not {total:,.2f}")
        if sub is not None and line_totals and len(line_totals) == len(lines) and not any(abs(added - x) <= NEAR for x in (sub, sub - discount, total)):
            problems.setdefault("subtotal", f"The lines add up to {added:,.2f}, not {sub:,.2f}")
    if not lines:
        problems["lines"] = "No invoice lines were found. Add them if you need them"
    return problems


def repeated(invoices: list[dict]) -> dict[int, str]:
    """The same supplier and number twice usually means the same invoice was sent twice."""
    seen, twice = {}, {}
    for i, invoice in enumerate(invoices):
        fields = invoice["fields"]
        key = tuple(re.sub(r"\W", "", fields.get(k, "").lower()) for k in ("supplier", "number"))
        if not all(key):
            continue
        if key in seen:
            twice[i] = f"This invoice is also in {invoices[seen[key]]['file']}"
        else:
            seen[key] = i
    return twice


__all__ = ["FIELDS", "NAMES", "check", "repeated"]
