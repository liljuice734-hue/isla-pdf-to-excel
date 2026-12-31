"""python -m app                                  opens the web page
python -m app one.pdf two.pdf --out result.xlsx   reads files without the page; unclear cells are yellow
"""

import argparse
import os
import sys
from pathlib import Path

from app.excel import build
from app.main import app, read_all


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app", description="Reads PDF invoices into Excel.")
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--out", type=Path, default=Path("invoices.xlsx"))
    given = parser.parse_args()
    if not given.files:
        import uvicorn

        port = int(os.environ.get("PORT", "8090"))
        print(f"\n  Open http://127.0.0.1:{port}\n", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        return 0
    if missing := [str(f) for f in given.files if not f.is_file()]:
        print("Not found:", ", ".join(missing))
        return 2
    if given.out.exists():
        print(f"{given.out} already exists. Choose another name with --out.")
        return 2
    found = read_all([(f.name, f.read_bytes()) for f in given.files], pictures=False)
    given.out.write_bytes(build(found["invoices"], found["not_read"]))
    unclear = sum(len(i["problems"]) for i in found["invoices"])
    print(f"{given.out}: {len(found['invoices'])} invoices, {unclear} values to check (yellow), {len(found['not_read'])} files not read.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
