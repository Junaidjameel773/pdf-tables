"""HTTP API."""

import os
from typing import Annotated

from fastapi import FastAPI, Form, HTTPException, UploadFile
from pdfplumber.utils.exceptions import PdfminerException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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
@app.post("/extract")
def extract(
    file: UploadFile,
    pages: Annotated[str | None, Form()] = None,
    strategy: Annotated[str, Form()] = "auto",
) -> list[Table]:
    """Return the tables of an uploaded PDF, limited to `pages` such as "1,3-5" if given."""
    if file.size > MAX_UPLOAD_MB * MEGABYTE:
        raise too_large()
    try:
        return extract_tables(file.file, pages, strategy)
    except PdfminerException as exc:
        raise HTTPException(422, "cannot read the file, is it a valid PDF?") from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
