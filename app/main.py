"""The web page and its API. Files are read in memory for one request and are never saved."""

from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from app.checks import FIELDS, check, repeated
from app.excel import build
from app.reading import MAX_BYTES, NotRead, read_invoice

HERE = Path(__file__).parent
SAMPLES = HERE.parent / "samples"
MOST = 20
Short = Annotated[str, StringConstraints(max_length=300, pattern=r"^[^\x00-\x08\x0b-\x1f]*$")]
Long = Annotated[str, StringConstraints(max_length=2000, pattern=r"^[^\x00-\x08\x0b-\x1f]*$")]


class Line(BaseModel):
    description: Long = ""
    quantity: Short = ""
    price: Short = ""
    total: Short = ""


class Edited(BaseModel):
    file: Short
    fields: dict[Short, Short]
    lines: Annotated[list[Line], Field(max_length=1000)]
    doubts: dict[Short, Short] = {}
    confirmed: Annotated[list[Short], Field(max_length=1100)] = []
    changed: Annotated[list[Short], Field(max_length=1100)] = []


class Missed(BaseModel):
    file: Short
    why: Short


class Batch(BaseModel):
    invoices: Annotated[list[Edited], Field(max_length=MOST)]
    not_read: Annotated[list[Missed], Field(max_length=MOST)] = []


def read_all(files: list[tuple[str, bytes]], pictures: bool = True) -> dict:
    invoices, not_read = [], []
    for name, data in files:
        try:
            invoices.append(asdict(read_invoice(name, data, pictures)))
        except NotRead as problem:
            not_read.append({"file": name, "why": str(problem)})
    for invoice in invoices:
        invoice["doubts"] = {k: v["doubt"] for k, v in invoice["fields"].items() if v["doubt"]}
        invoice["places"] = {k: {"page": v["page"], "box": v["box"]} for k, v in invoice["fields"].items() if v["box"]}
        invoice["fields"] = {k: v["value"] for k, v in invoice["fields"].items()}
        invoice["confirmed"], invoice["changed"] = [], []
    add_problems(invoices)
    return {"invoices": invoices, "not_read": not_read}


def add_problems(invoices: list[dict]) -> None:
    twice = repeated(invoices)
    for i, invoice in enumerate(invoices):
        invoice["problems"] = check(invoice["fields"], invoice["lines"], invoice["doubts"])
        if i in twice:
            invoice["problems"]["repeat"] = twice[i]


app = FastAPI(title="Isla PDF to Excel", docs_url=None, redoc_url=None)


@app.middleware("http")
async def guard(request: Request, call_next):
    size = request.headers.get("content-length", "0")
    if size.isdigit() and int(size) > MOST * MAX_BYTES:
        return Response('{"detail":"These files are too large together."}', 413, media_type="application/json")
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/api/read")
def read(files: Annotated[list[UploadFile], File()]):
    if len(files) > MOST:
        raise HTTPException(422, f"Add at most {MOST} files at a time.")
    return read_all([(Path(f.filename or "file.pdf").name, f.file.read(MAX_BYTES + 1)) for f in files])


@app.get("/api/samples")
def samples():
    return read_all([(p.name, p.read_bytes()) for p in sorted(SAMPLES.glob("*.pdf"))])


@app.post("/api/check")
def recheck(batch: Batch):
    """Check again after a person changed something."""
    invoices = batch.model_dump()["invoices"]
    add_problems(invoices)
    return [i["problems"] for i in invoices]


@app.post("/api/excel")
def excel(batch: Batch):
    data = batch.model_dump()
    add_problems(data["invoices"])
    for invoice in data["invoices"]:
        invoice["fields"] = {k: invoice["fields"].get(k, "") for k in FIELDS}
        places = {*FIELDS, *(f"line-{i}" for i in range(len(invoice["lines"])))}
        invoice["confirmed"] = [k for k in invoice["confirmed"] if k in invoice["problems"]]
        invoice["changed"] = [k for k in invoice["changed"] if k in places]
        if left := [k for k in invoice["problems"] if k not in invoice["confirmed"]]:
            raise HTTPException(409, f"{invoice['file']} still has {len(left)} to check.")
    return Response(build(data["invoices"], data["not_read"]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="invoices.xlsx"'})


@app.get("/")
def page():
    return FileResponse(HERE / "web" / "index.html")


app.mount("/", StaticFiles(directory=HERE / "web"), name="web")
