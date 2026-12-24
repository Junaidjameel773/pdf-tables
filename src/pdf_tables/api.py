"""HTTP API."""

import io
import os
import re
import zipfile
from pathlib import PureWindowsPath
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Response, UploadFile
from pdfplumber.utils.exceptions import PdfminerException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pdf_tables.cli import csv_files
from pdf_tables.extract import Table, extract_tables

MEGABYTE = 1024 * 1024
MAX_UPLOAD_MB = int(os.environ.get("PDF_TABLES_MAX_UPLOAD_MB", "20"))


def too_large() -> HTTPException:
    return HTTPException(413, f"the PDF is larger than the limit of {MAX_UPLOAD_MB} MB")


class BodyLimit:
    """Stop reading a request once it exceeds the upload limit, so it cannot fill the disk."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            # The extra megabyte is for the form around the file, whose own size is checked later
            if received > (MAX_UPLOAD_MB + 1) * MEGABYTE:
                raise too_large()
            return message

        await self.app(scope, limited_receive if scope["type"] == "http" else receive, send)


app = FastAPI(title="pdf-tables")
app.add_middleware(BodyLimit)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Not async: FastAPI then runs it in a worker thread, so extraction does not block the event loop
@app.post(
    "/extract",
    response_model=list[Table],
    responses={200: {"content": {"text/csv": {}, "application/zip": {}}}},
)
def extract(
    file: UploadFile,
    pages: Annotated[str | None, Form()] = None,
    strategy: Annotated[str, Form()] = "auto",
    output_format: Annotated[Literal["json", "csv"], Form(alias="format")] = "json",
) -> list[Table] | Response:
    """Return the tables of an uploaded PDF, limited to `pages` such as "1,3-5" if given.

    With `format=csv`, one table is returned as a CSV file and several as a zip of CSV files.
    """
    if file.size > MAX_UPLOAD_MB * MEGABYTE:
        raise too_large()
    try:
        tables = extract_tables(file.file, pages, strategy)
    except PdfminerException as exc:
        raise HTTPException(422, "cannot read the file, is it a valid PDF?") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return tables if output_format == "json" else csv_response(file.filename, tables)


def csv_response(pdf_name: str, tables: list[Table]) -> Response:
    if not tables:
        raise HTTPException(404, "no tables found")
    # Clients may send a full path. PureWindowsPath splits at both / and \
    stem = PureWindowsPath(pdf_name).stem
    files = csv_files(stem, tables)
    if len(files) == 1:
        ((name, content),) = files.items()
        media_type = "text/csv"
    else:
        name, media_type = f"{stem}.zip", "application/zip"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for member, text in files.items():
                archive.writestr(member, text)
        content = buffer.getvalue()
    # The exact name is percent-encoded. Clients such as curl only read the plain one, where
    # anything that could break the header is replaced
    plain = re.sub(r"[^\w .-]", "_", name, flags=re.ASCII)
    disposition = f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": disposition})
