# Isla PDF to Excel: first version

31 December 2026. On GitHub. Not on the website.

The name was changed from PDF Invoice to Excel to Isla PDF to Excel on the same day. All tests were run again and passed.

## Built

A reader for PDF invoices, checks on the amounts, a review page, an Excel file, a command without the page, and 5 invented invoices.

## Checks

| Check | Result |
| --- | --- |
| Tests | 50 passed |
| Full visit in Edge: samples, correcting, confirming, download, adding and removing a line, a bad file | Worked, no script errors |
| The downloaded Excel file, opened and read | Values match the sample invoices |
| Phone width | Nothing too wide |

The tests found one mistake, now fixed: the Excel file crashed when a value had been confirmed.

While recording the demo, the date boxes showed the month first beside a note that said "day first". Dates are now also written in words, such as 3 December 2026.

## Not tested

Real suppliers' invoices. This matters most: real layouts differ more than the samples do. The limits are in the README.
