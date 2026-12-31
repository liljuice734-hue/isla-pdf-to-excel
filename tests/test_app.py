import io
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from reportlab.pdfgen.canvas import Canvas

sys.path.insert(0, str(Path(__file__).parent.parent))
from app.__main__ import main  # noqa: E402
from app.checks import check  # noqa: E402
from app.main import app, read_all  # noqa: E402
from app.reading import NotRead, read_invoice  # noqa: E402
from app.values import amount, day  # noqa: E402

SAMPLES = Path(__file__).parent.parent / "samples"
web = TestClient(app)


def pdf(*texts, password=None):
    """A small PDF. Each text is (x, y from the top, words) or (x, y, words, size)."""
    out = io.BytesIO()
    c = Canvas(out, pagesize=(595, 842), encrypt=password)
    for x, y, words, *size in texts:
        c.setFont("Helvetica", size[0] if size else 10)
        c.drawString(x, 842 - y, words)
    c.save()
    return out.getvalue()


def fields(data, name="a.pdf"):
    return {k: v.value for k, v in read_invoice(name, data, pictures=False).fields.items()}


@pytest.fixture(scope="module")
def samples():
    return web.get("/api/samples").json()


@pytest.mark.parametrize("text,value,currency", [
    ("1,234.50", "1234.50", ""), ("K1,234.50", "1234.50", "ZMW"), ("ZMW 1 234.50", "1234.50", "ZMW"), ("$99", "99", "USD"), ("(45.00)", "-45.00", ""),
    ("-359.00", "-359.00", ""), ("1.234,50", "1234.50", ""), ("1 234,50", "1234.50", ""), ("735.00 ZMW", "735.00", "ZMW")])
def test_amounts(text, value, currency):
    assert amount(text)[:2] == (Decimal(value), currency)


@pytest.mark.parametrize("text", ["", "K", "12 Dec", "MPW-2041", "1,23,4", "1.2.3", "097 000 00a", "12,5000"])
def test_not_amounts(text):
    assert amount(text) is None


@pytest.mark.parametrize("text,value,doubt", [
    ("14 December 2026", "2026-12-14", False), ("Dec 14, 2026", "2026-12-14", False), ("2026-12-14", "2026-12-14", False), ("14/12/2026", "2026-12-14", False),
    ("03/12/2026", "2026-12-03", True), ("12/14/2026", "2026-12-14", True), ("14.12.26", "2026-12-14", True), ("05/05/2026", "2026-05-05", False), ("1st Jan 2027", "2027-01-01", False)])
def test_dates_and_their_doubts(text, value, doubt):
    found = day(text)
    assert found[0].isoformat() == value and bool(found[1]) == doubt


@pytest.mark.parametrize("text", ["31/02/2026", "tomorrow", "14 Foo 2026", "99/99/2026", ""])
def test_not_dates(text):
    assert day(text) is None


def test_a_clear_invoice_needs_no_help(samples):
    one = samples["invoices"][0]
    assert one["problems"] == {}
    assert one["fields"] == {"supplier": "Mosi Print Works", "tpin": "1000000011", "number": "MPW-2041", "date": "2026-12-14", "due": "2027-01-13", "currency": "ZMW",
                             "subtotal": "9170.00", "discount": "", "tax": "1467.20", "total": "10637.20"}
    assert [(x["description"], x["quantity"], x["price"], x["total"]) for x in one["lines"]] == [
        ("School report books, A4", "400", "18.50", "7400.00"), ("Exam timetable posters A2, full colour, laminated", "25", "42.00", "1050.00"), ("Binding, spiral", "60", "12.00", "720.00")]


def test_values_below_their_labels_and_unclear_dates(samples):
    two = samples["invoices"][1]
    f = two["fields"]
    assert (f["supplier"], f["number"], f["date"], f["due"], f["total"], f["currency"]) == ("Kafue Bend Lodge", "KBL/2026/118", "2026-12-03", "2026-12-17", "14980.00", "ZMW")
    assert list(two["problems"]) == ["date"] and two["problems"]["date"] == "“03/12/2026” was read with the day first: 3 December 2026"
    assert [x["quantity"] for x in two["lines"]] == ["2", "6", "24"]


def test_wrong_arithmetic_is_found(samples):
    three = samples["invoices"][2]
    assert (three["fields"]["supplier"], three["fields"]["tpin"], three["fields"]["discount"]) == ("Copperline Electrical Ltd", "1000000033", "359.00")
    assert set(three["problems"]) == {"total", "line-2"}
    assert "7,912.36, not 7,921.36" in three["problems"]["total"] and "1,500.00, not 1,250.00" in three["problems"]["line-2"]


def test_a_scan_and_a_repeated_invoice(samples):
    assert [n["file"] for n in samples["not_read"]] == ["4-riverside-hardware-scan.pdf"] and "scan" in samples["not_read"][0]["why"]
    assert "also in 2-kafue-bend-lodge.pdf" in samples["invoices"][3]["problems"]["repeat"]


def test_every_value_points_at_its_place(samples):
    for invoice in samples["invoices"]:
        assert invoice["pages"][0]["image"].startswith("data:image/jpeg;base64,")
        for name, value in invoice["fields"].items():
            if value:
                x0, y0, x1, y1 = invoice["places"][name]["box"]
                assert 0 <= x0 < x1 <= 595.3 and 0 <= y0 < y1 <= 841.9


def test_similar_labels_are_not_mixed_up():
    f = fields(pdf((50, 60, "Test Supplier", 18), (50, 100, "Due date: 31 Dec 2026"), (50, 115, "Date: 1 Dec 2026"), (50, 130, "Invoice No. 77"), (50, 160, "Total excl. VAT"), (300, 160, "100.00"),
                   (50, 175, "Total VAT"), (300, 175, "16.00"), (50, 190, "Total"), (300, 190, "116.00"), (50, 205, "Paid"), (300, 205, "16.00"), (50, 220, "Balance due"), (300, 220, "100.00")))
    assert (f["date"], f["due"], f["number"], f["subtotal"], f["tax"], f["total"]) == ("2026-12-01", "2026-12-31", "77", "100.00", "16.00", "116.00")


def test_missing_values_are_asked_for_and_not_invented():
    read = read_all([("a.pdf", pdf((50, 60, "Test Supplier", 18), (50, 100, "Thank you for your business, see you again")))], False)["invoices"][0]
    assert read["fields"]["total"] == read["fields"]["number"] == read["fields"]["date"] == ""
    assert {"number", "date", "total", "currency", "lines"} <= set(read["problems"])


def test_two_different_totals_are_a_doubt():
    read = read_invoice("a.pdf", pdf((50, 60, "Test Supplier", 18), (50, 100, "Total"), (300, 100, "90.00"), (50, 120, "Total"), (300, 120, "116.00")), False)
    assert read.fields["total"].value == "116.00" and "90.00" in read.fields["total"].doubt


@pytest.mark.parametrize("data,words", [(b"hello", "not a PDF"), (b"%PDF-1.7 broken", "damaged"), (b"", "not a PDF"), (pdf((50, 50, "Secret invoice text here"), password="x"), "password"),
                                        (b"%PDF-" + b"0" * (10 * 1024 * 1024), "larger than 10 MB")])
def test_bad_files_are_explained(data, words):
    with pytest.raises(NotRead, match=words):
        read_invoice("a.pdf", data)


def test_checks():
    good = {"supplier": "A", "number": "1", "date": "2026-12-01", "currency": "ZMW", "total": "116.00", "subtotal": "100", "tax": "16"}
    line = [{"quantity": "2", "price": "50", "total": "100"}]
    assert check(good, line) == {}
    assert check(good | {"subtotal": "", "tax": "16"}, line) == {}  # added up from the lines
    assert check(good | {"subtotal": "", "tax": "16"}, [{"quantity": "1", "price": "116", "total": "116"}]) == {}  # prices that already include VAT
    assert check(good | {"subtotal": ""}, [{"quantity": "1", "price": "90", "total": "90"}]).keys() == {"total"}
    assert "due" in check(good | {"due": "2026-11-01"}, line)
    assert "currency" in check(good | {"currency": "kwacha"}, line)
    assert "total" in check(good | {"total": "abc"}, line)
    assert "date" in check(good | {"date": "2026-02-31"}, line)


def to_send(samples):
    keep = ("file", "fields", "lines", "doubts", "confirmed")
    return {"invoices": [{k: i[k] for k in keep} for i in samples["invoices"]], "not_read": samples["not_read"]}


def test_excel_waits_for_a_person(samples):
    batch = to_send(samples)
    refused = web.post("/api/excel", json=batch)
    assert refused.status_code == 409 and "still has 1 to check" in refused.json()["detail"]
    for sent, seen in zip(batch["invoices"], samples["invoices"], strict=True):
        sent["confirmed"] = list(seen["problems"])
    batch["invoices"][0]["changed"] = ["due", "line-0", "invented"]
    answer = web.post("/api/excel", json=batch)
    book = load_workbook(io.BytesIO(answer.content))
    assert book.sheetnames == ["Invoices", "Lines", "Not read"]
    rows = list(book["Invoices"].values)
    assert len(rows) == 5 and rows[1][1] == "Mosi Print Works" and rows[1][10] == 10637.2 and rows[1][4] == datetime(2026, 12, 14)
    assert rows[1][2] == "1000000011"  # kept as text, so nothing is lost
    assert rows[1][11] == "Due date, Line 1" and "Total" in rows[3][12] and "7,912.36" in rows[3][13]
    assert book["Lines"].max_row == 13 and book["Invoices"]["K2"].number_format == "#,##0.00"


def test_a_correction_is_checked_again(samples):
    batch = to_send(samples)
    batch["invoices"][2]["fields"] = batch["invoices"][2]["fields"] | {"total": "7912.36"}
    assert set(web.post("/api/check", json=batch).json()[2]) == {"line-2"}


def test_text_cannot_become_a_formula():
    invoice = {"file": "=1+1.pdf", "fields": {"supplier": "=HYPERLINK(\"x\")", "number": "+1", "date": "2026-12-01", "currency": "ZMW", "total": "5"},
               "lines": [{"description": "@SUM(A1)", "quantity": "1", "price": "5", "total": "5"}]}
    book = load_workbook(io.BytesIO(web.post("/api/excel", json={"invoices": [invoice]}).content))
    assert all(cell.data_type != "f" for sheet in book for row in sheet for cell in row)
    assert book["Invoices"]["B2"].value == '=HYPERLINK("x")'


def test_limits():
    assert web.post("/api/read", files=[("files", (f"{i}.pdf", b"x")) for i in range(21)]).status_code == 422
    assert web.post("/api/excel", json={"invoices": [{"file": "a", "fields": {"supplier": "a\x00"}, "lines": []}]}).status_code == 422


def test_without_the_page(tmp_path, monkeypatch, capsys):
    out = tmp_path / "result.xlsx"
    monkeypatch.setattr(sys, "argv", ["app", *map(str, sorted(SAMPLES.glob("*.pdf"))), "--out", str(out)])
    assert main() == 0 and "4 invoices, 5 values to check (yellow), 1 files not read" in capsys.readouterr().out
    sheet = load_workbook(out)["Invoices"]
    assert sheet["E3"].fill.fgColor.rgb == "00FFE14D" and "day first" in sheet["E3"].comment.text and sheet["E2"].fill.fgColor.rgb != "00FFE14D"
    assert main() == 2  # never writes over a file


