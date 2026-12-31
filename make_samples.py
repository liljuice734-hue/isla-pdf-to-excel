"""Makes the invented invoices in samples/. Each has a different layout. Needs requirements-dev.txt."""

import io
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

OUT = Path(__file__).parent / "samples"
W, H = A4


class Paper:
    def __init__(self, name):
        self.c = Canvas(str(OUT / name), pagesize=A4, invariant=1)
        self.c.setTitle("Invented invoice for a demo")

    def text(self, x, y, words, size=10, bold=False, right=False, colour=(0.12, 0.13, 0.16)):
        self.c.setFillColorRGB(*colour)
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        (self.c.drawRightString if right else self.c.drawString)(x, H - y, words)

    def rule(self, y, x0=50, x1=W - 50, width=0.7):
        self.c.setLineWidth(width)
        self.c.line(x0, H - y, x1, H - y)

    def fill(self, x, y, w, h, colour):
        self.c.setFillColorRGB(*colour)
        self.c.rect(x, H - y - h, w, h, stroke=0, fill=1)

    def table(self, y, heads, rows, xs, step=22, long=None):
        for x, head in zip(xs, heads, strict=True):
            self.text(x, y, head, 9, True, right=x != xs[0])
        self.rule(y + 7)
        for row in rows:
            y += step
            for x, value in zip(xs, row, strict=True):
                self.text(x, y, value, right=x != xs[0])
            if long and row is rows[long[0]]:
                y += 13
                self.text(xs[0], y, long[1])
        self.rule(y + 10)
        return y + 10

    def note(self):
        self.text(50, 800, "Invented invoice for a software demo. Do not pay it.", 8, colour=(0.45, 0.45, 0.5))
        self.c.save()


def clean():
    p = Paper("1-mosi-print-works.pdf")
    p.text(50, 70, "Mosi Print Works", 20, True)
    for i, t in enumerate(("14 Industrial Road, Ndola", "TPIN: 1000000011", "accounts@mosiprint.example")):
        p.text(50, 90 + i * 14, t, 9)
    p.text(W - 50, 70, "TAX INVOICE", 14, True, True)
    for i, (a, b) in enumerate((("Invoice No:", "MPW-2041"), ("Invoice Date:", "14 December 2026"), ("Due Date:", "13 January 2027"))):
        p.text(370, 96 + i * 16, a)
        p.text(W - 50, 96 + i * 16, b, right=True)
    p.text(50, 170, "Bill to", 9, True)
    p.text(50, 185, "Baobab Learning Centre")
    p.text(50, 199, "TPIN: 1000000099", 9)
    y = p.table(240, ("Description", "Qty", "Unit price", "Amount"), (("School report books, A4", "400", "18.50", "7,400.00"), ("Exam timetable posters", "25", "42.00", "1,050.00"),
                ("Binding, spiral", "60", "12.00", "720.00")), (50, 350, 440, W - 50), long=(1, "A2, full colour, laminated"))
    for i, (a, b) in enumerate((("Subtotal", "9,170.00"), ("VAT (16%)", "1,467.20"), ("Total (ZMW)", "10,637.20"))):
        p.text(440, y + 24 + i * 18, a, bold=i == 2, right=True)
        p.text(W - 50, y + 24 + i * 18, b, bold=i == 2, right=True)
    p.note()


def boxed(name="2-kafue-bend-lodge.pdf"):
    p = Paper(name)
    p.fill(0, 0, W, 84, (0.13, 0.27, 0.36))
    p.text(50, 50, "Kafue Bend Lodge", 22, True, colour=(1, 1, 1))
    p.text(50, 68, "Plot 7, River Road, Kafue   |   TPIN 1000000022", 9, colour=(1, 1, 1))
    p.text(50, 120, "INVOICE", 13, True)
    for x, a, b in ((50, "INVOICE NUMBER", "KBL/2026/118"), (200, "DATE", "03/12/2026"), (320, "PAYMENT DUE", "17/12/2026"), (440, "BOOKED BY", "Mutinta Phiri")):
        p.text(x, 146, a, 7.5, True, colour=(0.4, 0.42, 0.48))
        p.text(x, 160, b, 10.5)
    y = p.table(205, ("Details", "Nights", "Rate", "Total"), (("Conference hall, full day", "2", "K3,200.00", "K6,400.00"), ("Twin room with breakfast", "6", "K850.00", "K5,100.00"),
                ("Lunch buffet, per person", "24", "K145.00", "K3,480.00")), (50, 350, 440, W - 50))
    p.text(50, y + 26, "Prices include VAT.", 9)
    p.text(440, y + 28, "Total due", 12, True, True)
    p.text(W - 50, y + 28, "K14,980.00", 12, True, True)
    p.note()


def wrong_sum():
    p = Paper("3-copperline-electrical.pdf")
    p.text(50, 66, "INVOICE", 11, True)
    p.text(W - 50, 70, "Copperline Electrical Ltd", 17, True, True)
    p.text(W - 50, 86, "Shop 3, Freedom Way, Kitwe", 9, right=True)
    p.text(W - 50, 99, "VAT Reg No: 1000000033", 9, right=True)
    for i, t in enumerate(("Invoice #: CE-7730", "Date: 9 Dec 2026", "Due: 23 Dec 2026", "Customer: Copper Kettle Cafe")):
        p.text(50, 96 + i * 15, t)
    y = p.table(200, ("Item", "Quantity", "Price each", "Line total"), (("LED flood light, 50 W", "8", "310.00", "2,480.00"), ("Cable, 2.5 mm, 100 m roll", "3", "1,150.00", "3,450.00"),
                ("Fitting and testing, hours", "6", "250.00", "1,250.00")), (50, 350, 440, W - 50))
    for i, (a, b) in enumerate((("Sub-total", "7,180.00"), ("Less discount (5%)", "-359.00"), ("VAT @ 16%", "1,091.36"), ("Grand total", "K 7,921.36"))):
        p.text(440, y + 24 + i * 18, a, bold=i == 3, right=True)
        p.text(W - 50, y + 24 + i * 18, b, bold=i == 3, right=True)
    p.note()


def scan():
    from PIL import Image, ImageDraw, ImageFont

    picture = Image.new("L", (1240, 1754), 246)
    draw, big, small = ImageDraw.Draw(picture), ImageFont.load_default(46), ImageFont.load_default(28)
    draw.text((110, 130), "Riverside Hardware", 40, font=big)
    for i, line in enumerate(("Cash sale invoice 5512", "11/12/26", "", "2 x Paint 5 L           K 640.00", "1 x Roller set          K 95.00", "", "TOTAL                   K 735.00", "", "Invented for a demo")):
        draw.text((110, 240 + i * 62), line, 60, font=small)
    out = io.BytesIO()
    picture.rotate(1.3, fillcolor=228).save(out, "JPEG", quality=55)
    p = Paper("4-riverside-hardware-scan.pdf")
    p.c.drawImage(ImageReader(out), 0, 0, W, H)
    p.c.save()


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    clean()
    boxed()
    wrong_sum()
    scan()
    boxed("5-kafue-bend-lodge-again.pdf")
    print("Made", len(list(OUT.glob("*.pdf"))), "files in", OUT)
