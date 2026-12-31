"""Turns printed text into amounts and dates, and says when the text could mean something else."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation

CURRENCY = {"K": "ZMW", "ZMW": "ZMW", "ZK": "ZMW", "$": "USD", "US$": "USD", "USD": "USD", "R": "ZAR", "ZAR": "ZAR", "€": "EUR", "EUR": "EUR", "£": "GBP", "GBP": "GBP"}
_SIGN = r"(?:ZMW|ZK|K|US\$|USD|\$|ZAR|R|EUR|€|GBP|£)"
_AMOUNT = re.compile(rf"^\(?-?\s*(?P<c1>{_SIGN})?\s*(?P<m>-)?\s*(?P<n>\d[\d ,.]*)\s*(?P<c2>{_SIGN})?\s*\)?$", re.I)
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def amount(text: str) -> tuple[Decimal, str, str] | None:
    """(value, currency or "", doubt or ""), or None when the text is not an amount."""
    text = text.replace("\u00a0", " ").strip()
    found = _AMOUNT.match(text)
    if not found:
        return None
    number, doubt = found["n"].strip(), ""
    if re.fullmatch(r"\d{1,3}([ ,]\d{3})+(\.\d{1,3})?|\d+(\.\d+)?", number):
        number = number.replace(",", "").replace(" ", "")
    elif re.fullmatch(r"(\d{1,3}([ .]\d{3})+|\d+),\d{2}", number):
        doubt = f"“{text}” was read with the comma as the decimal point"
        number = number.replace(".", "").replace(" ", "").replace(",", ".")
    else:
        return None
    try:
        value = Decimal(number)
    except InvalidOperation:
        return None
    if value >= 10**12:
        return None
    negative = found["m"] or text.startswith("-") or (text.startswith("(") and text.endswith(")"))
    return -value if negative else value, CURRENCY.get((found["c1"] or found["c2"] or "").upper(), ""), doubt


def day(text: str) -> tuple[date, str] | None:
    """(date, doubt or ""), or None when the text is not a date. Day first, as in Zambia."""
    text, doubt = text.strip().rstrip("."), ""
    if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text):
        y, mo, d = map(int, m.groups())
    elif m := re.fullmatch(r"(\d{1,2})\s*[-/. ]\s*(\d{1,2})\s*[-/. ]\s*(\d{4}|\d{2})", text):
        d, mo, y = map(int, m.groups())
        if mo > 12 >= d:
            d, mo, doubt = mo, d, f"“{text}” only makes sense with the month first"
        elif d <= 12 and d != mo:
            doubt = f"“{text}” was read with the day first"
    elif m := re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?[\s-]+([A-Za-z]{3,9})\.?,?[\s-]+(\d{4}|\d{2})", text):
        d, mo, y = int(m[1]), MONTHS.get(m[2][:3].lower(), 0), int(m[3])
    elif m := re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", text):
        d, mo, y = int(m[2]), MONTHS.get(m[1][:3].lower(), 0), int(m[3])
    else:
        return None
    if y < 100:
        y, doubt = y + 2000, doubt or f"“{text}” has a short year"
    try:
        found = date(y, mo, d)
    except ValueError:
        return None
    return found, f"{doubt}: {in_words(found)}" if doubt else ""


def in_words(d: date) -> str:
    """3 December 2026. A date box may show the month first, so this is what a person should check."""
    return f"{d.day} {d:%B %Y}"
