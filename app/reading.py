"""Finds the values of an invoice in a PDF that has real text in it.

Every value keeps the place where it was found, so that a person can check it against the page.
"""

import base64
import io
import re
from dataclasses import dataclass, field
from decimal import Decimal

import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

from app.values import amount, day

MAX_BYTES, MAX_PAGES, SCALE = 10 * 1024 * 1024, 10, 1.6
FIELDS = ("supplier", "tpin", "number", "date", "due", "currency", "subtotal", "discount", "tax", "total")
MONEY = ("subtotal", "discount", "tax", "total")


class NotRead(Exception):
    """This file cannot be read. The text says why, for the person using the app."""


@dataclass
class Cell:
    """Words printed close together."""
    text: str
    page: int
    x0: float
    x1: float
    top: float
    bottom: float
    size: float

    @property
    def box(self) -> list[float]:
        return [round(v, 1) for v in (self.x0, self.top, self.x1, self.bottom)]


@dataclass
class Value:
    value: str = ""
    doubt: str = ""
    page: int | None = None
    box: list[float] | None = None


@dataclass
class Invoice:
    file: str
    fields: dict[str, Value]
    lines: list[dict]
    notes: list[str] = field(default_factory=list)
    pages: list[dict] = field(default_factory=list)


LABELS = {  # tried in order: the first pattern that gives a value wins
    "number": [r"(?:tax |sales )?invoice\s*(?:no|number|num|nr|#|ref|reference|id)\b\.?|invoice\s*#", r"inv\.?\s*(?:no|#)\.?|document\s*(?:no|number)\.?|(?:our )?ref(?:erence)?(?: no)?\.?"],
    "date": [r"(?:tax )?invoice date|date of (?:issue|invoice)|issue date|date issued|issued(?: on)?", r"date"],
    "due": [r"(?:payment )?due(?: date| on| by)?|pay(?:able)? (?:by|before)|date due"],
    "tpin": [r"(?:supplier )?t\.?p\.?i\.?n\.?(?: no\.?| number)?", r"tax (?:id|no|number|reg\w*)\.?|vat (?:no|number|reg\w*)\.?(?: no\.?)?"],
    "subtotal": [r"sub\s*-?\s*total(?: \(?excl.*)?|(?:total|amount) (?:excl\w*|before)\.? (?:vat|tax)|net(?: total| amount)?|taxable (?:amount|value)"],
    "discount": [r"(?:less )?discount(?: \(?\d+(?:\.\d+)?\s*%\)?)?"],
    "tax": [r"(?:total )?(?:vat|tax)(?: amount| total)?(?:\s*[(@]?\s*@?\s*\d+(?:\.\d+)?\s*%\s*\)?)?(?: \(?vat\)?)?"],
    "total": [r"(?:grand|invoice) total(?: \(?(?:zmw|usd|zar|k)\)?)?|total (?:due|payable|amount|amount due|incl\w*\.? (?:vat|tax)|\(?incl.*\)?)", r"total(?: \(?(?:zmw|usd|zar|k)\)?)?", r"(?:amount|balance) (?:due|payable)"],
}
COLUMNS = {
    "description": r"(?:item )?description|details?|particulars|item|product|service|goods|work done",
    "quantity": r"qty\.?|quantity|units?|hours|hrs|nights|days|pcs|pieces|no\.? of units",
    "price": r"(?:unit )?(?:price|cost|rate)(?: \(?\w+\)?)?|price each|each",
    "total": r"(?:line )?(?:total|amount)(?: \(?\w+\)?)?|value",
}
TITLE = re.compile(r"(?:tax |sales |original |copy )*invoice(?: copy)?|statement|receipt|bill to|page.*", re.I)
BUYER = re.compile(r"(?:bill(?:ed)?|invoice(?:d)?|sold|deliver(?:ed)?|ship) to|customer|client|to:", re.I)


def _cells(page, number: int) -> list[list[Cell]]:
    """The page as printed lines, each split where there is a wide gap."""
    words = page.extract_words(x_tolerance=1.8, y_tolerance=2.5, extra_attrs=["size"], use_text_flow=False)
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: ((w["top"] + w["bottom"]) / 2, w["x0"])):
        middle = (word["top"] + word["bottom"]) / 2
        if rows and abs(middle - sum((w["top"] + w["bottom"]) / 2 for w in rows[-1]) / len(rows[-1])) < 3.5:
            rows[-1].append(word)
        else:
            rows.append([word])
    lines = []
    for row in rows:
        cells: list[list[dict]] = []
        for word in sorted(row, key=lambda w: w["x0"]):
            if cells and word["x0"] - cells[-1][-1]["x1"] < max(5.5, 0.62 * word["size"]):
                cells[-1].append(word)
            else:
                cells.append([word])
        lines.append([Cell(" ".join(w["text"] for w in c), number, c[0]["x0"], c[-1]["x1"], min(w["top"] for w in c),
                           max(w["bottom"] for w in c), max(w["size"] for w in c)) for c in cells])
    return lines


def _number(text: str):
    text = text.strip(" :#").split("  ")[0]
    return (text, "") if re.fullmatch(r"(?=.*\d)[A-Za-z0-9][A-Za-z0-9/._ -]{0,38}", text) and not day(text) and len(text.split()) <= 3 else None


def _tpin(text: str):
    digits = re.sub(r"[\s-]", "", text.strip(" :"))
    return (digits, "" if len(digits) == 10 else "A TPIN has 10 digits") if re.fullmatch(r"\d{8,12}", digits) else None


def _money(text: str):
    found = amount(text.strip(" :"))
    return (found[0], found[2]) if found else None


def _day(text: str):
    found = day(text.strip(" :"))
    return (found[0].isoformat(), found[1]) if found else None


PARSE = {"number": _number, "tpin": _tpin, "date": _day, "due": _day, **dict.fromkeys(MONEY, _money)}


def _near(lines: list[list[Cell]], row: int, index: int, rest: str):
    """Places where the value of a label may be: after it, to its right, then below it."""
    label = lines[row][index]
    if rest.strip(" :#.-"):
        yield rest, label
        return
    if index + 1 < len(lines[row]):
        yield lines[row][index + 1].text, lines[row][index + 1]
    for below in lines[row + 1:row + 3]:
        for cell in below:
            if cell.page == label.page and cell.top - label.bottom < 22 and cell.x0 < label.x1 + 4 and cell.x1 > label.x0 - 4:
                yield cell.text, cell


def _find(name: str, lines: list[list[Cell]]) -> Value:
    for pattern in LABELS[name]:
        label, hits = re.compile(rf"(?:{pattern})(?=$|[\s:#.(-])", re.I), []
        for r, row in enumerate(lines):
            for i, cell in enumerate(row):
                match = label.match(cell.text)
                if not match:
                    continue
                for text, place in _near(lines, r, i, cell.text[match.end():]):
                    if (read := PARSE[name](text)) is not None:
                        hits.append((read, place))
                        break
        if hits:
            # A grand total is printed last. Everything else is printed first.
            (value, doubt), place = hits[-1] if name == "total" else hits[0]
            others = sorted({str(v) for (v, _), _ in hits} - {str(value)})
            if others and name != "tpin":
                doubt = doubt or f"The invoice also shows {', '.join(others[:3])}"
            if name in MONEY:
                value = f"{abs(value) if name == 'discount' else value:.2f}"
            return Value(str(value), doubt, place.page, place.box)
    return Value()


def _supplier(lines: list[list[Cell]], height: float) -> Value:
    """The largest writing near the top that is not a title or a label."""
    top, known = [], re.compile("|".join(p for group in LABELS.values() for p in group), re.I)
    for row in lines:
        for cell in row:
            if cell.page or cell.top > height * 0.3 or BUYER.match(cell.text):
                break
            if re.search(r"[A-Za-z]{2}", cell.text) and not TITLE.fullmatch(cell.text) and not known.match(cell.text) and not _number(cell.text):
                top.append(cell)
    if not top:
        return Value()
    best = max(top, key=lambda c: c.size)
    clear = sum(c.size > best.size - 0.5 for c in top) == 1
    return Value(best.text, "" if clear else "The supplier is not clearly marked", best.page, best.box)


def _table(lines: list[list[Cell]]) -> list[dict]:
    columns, found, last = None, [], None
    stop = re.compile("|".join(LABELS["subtotal"] + LABELS["total"] + LABELS["tax"] + LABELS["discount"]), re.I)
    for row in lines:
        heads = {}
        for cell in row:
            for name, pattern in COLUMNS.items():
                if name not in heads and re.fullmatch(pattern, cell.text.strip(" :"), re.I):
                    heads[name] = cell
                    break
        if "total" in heads and len(heads) >= 3 and "description" in heads:
            columns, last = heads, None
            continue
        if not columns:
            continue
        if any(stop.fullmatch(c.text.strip(" :")) for c in row):
            columns = None
            continue
        parts: dict[str, list[Cell]] = {}
        for cell in row:
            distance = {n: (max(h.x0 - cell.x1, cell.x0 - h.x1, 0), abs(h.x0 + h.x1 - cell.x0 - cell.x1)) for n, h in columns.items()}
            name = min(distance, key=distance.get)
            if name != "description" and amount(cell.text) is None:
                name = "description" if cell.x0 < columns["total"].x0 else ""
            parts.setdefault(name, []).append(cell)
        words = " ".join(c.text for c in parts.get("description", []))
        if "total" in parts and words:
            line = {"description": words, "page": row[0].page, "box": [round(v, 1) for v in (row[0].x0, min(c.top for c in row), row[-1].x1, max(c.bottom for c in row))]}
            for name in ("quantity", "price", "total"):
                value = amount(parts[name][0].text) if name in parts else None
                line[name] = "" if value is None else f"{value[0].normalize():f}" if name == "quantity" else f"{value[0]:.2f}" if value[0] == round(value[0], 2) else str(value[0])
            found.append(line)
            last = row
        elif words and last and row[0].page == last[0].page and row[0].top - last[0].bottom < 9 and len(parts) == 1:
            found[-1]["description"] += " " + words  # a long description that runs onto the next line
            found[-1]["box"][3], last = round(row[0].bottom, 1), row
    return found


def read_invoice(name: str, data: bytes, pictures: bool = True) -> Invoice:
    if len(data) > MAX_BYTES:
        raise NotRead("The file is larger than 10 MB.")
    if not data.lstrip()[:5] == b"%PDF-":
        raise NotRead("This is not a PDF file.")
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            if len(pdf.pages) > MAX_PAGES:
                raise NotRead(f"The file has more than {MAX_PAGES} pages. Split it into single invoices.")
            lines, pages = [], []
            for number, page in enumerate(pdf.pages):
                lines += _cells(page, number)
                if pictures:
                    out = io.BytesIO()
                    page.to_image(resolution=72 * SCALE).original.convert("RGB").save(out, "JPEG", quality=80)
                    pages.append({"width": float(page.width), "height": float(page.height), "image": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()})
            height = float(pdf.pages[0].height) if pdf.pages else 0
    except NotRead:
        raise
    except PdfminerException as problem:
        locked = "password" in repr(problem).lower()
        raise NotRead("The file is locked with a password." if locked else "The file is damaged and cannot be opened.") from problem
    except Exception as problem:  # a damaged PDF can fail in many ways
        raise NotRead("The file is damaged and cannot be opened.") from problem
    if sum(len(c.text) for row in lines for c in row) < 20:
        raise NotRead("This is a scan or photo with no text in it. Type it in by hand, or ask the supplier for the original PDF.")

    values = {name: _find(name, lines) for name in LABELS}
    values["supplier"] = _supplier(lines, height)
    signs = [(found[1], c) for row in lines for c in row for found in [amount(c.text)] if found and found[1]]
    words = [(m[0].upper(), c) for row in lines for c in row for m in [re.search(r"\b(ZMW|USD|ZAR|EUR|GBP)\b", c.text, re.I)] if m]
    known = {s for s, _ in signs + words}
    if known:
        sign, place = (signs + words)[0]
        values["currency"] = Value(sign, "More than one currency is printed" if len(known) > 1 else "", place.page, place.box)
    else:
        values["currency"] = Value("ZMW", "No currency is printed, so kwacha was assumed")
    return Invoice(name, {f: values[f] for f in FIELDS}, _table(lines), pages=pages)


def decimal(text: str) -> Decimal | None:
    found = amount(text) if text else None
    return found[0] if found else None
