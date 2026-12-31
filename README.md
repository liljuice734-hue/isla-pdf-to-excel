# Isla PDF to Excel

Reads PDF invoices into one Excel file, and asks a person about anything unclear. Built by IslaTech.

**Demo project.** The sample invoices are invented. No real business has used it yet.

## What it does

- Reads supplier, TPIN, invoice number, dates, currency, amounts and every line
- Shows the invoice next to the values, and marks where each one was found
- Adds the amounts up again. A wrong sum, an unclear date such as 03/12/2026, or an invoice sent twice is marked
- Gives you the Excel file only after a person has checked everything marked
- Writes in the Excel file what a person changed or confirmed

Files are read in memory on your computer. They are not saved or sent anywhere.

## Run it (Windows PowerShell, from this folder)

Needs Python 3.12.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app
```

Open http://127.0.0.1:8090 and choose **Try it with 5 invented invoices**.

Without the page, unclear cells are yellow in the Excel file:

```powershell
.\.venv\Scripts\python.exe -m app one.pdf two.pdf --out result.xlsx
```

## Test it

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

`make_samples.py` makes the sample invoices again.

## Known limits

- It cannot read scans or photos. It says so and lists them in the Excel file
- It finds values by common English labels, with fixed rules and no AI. An unusual layout may leave values empty or put them in the wrong box
- Not everything wrong can be noticed. A value that is misread but still adds up is not marked, so compare each invoice with its page
- One invoice for each PDF, up to 10 pages and 10 MB, and 20 files at a time
- It has only been tried on invented invoices. Try it on your own suppliers' invoices before relying on it
- Work that is not downloaded is lost when the page closes

Copyright IslaTech. All rights reserved.
