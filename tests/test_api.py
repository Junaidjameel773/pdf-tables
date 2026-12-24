import asyncio
import io
import threading
import zipfile

import pytest
from conftest import BORDERLESS_ROWS, ROWS
from fastapi.testclient import TestClient

from pdf_tables import Table, api

client = TestClient(api.app)


def upload(content, **data):
    return client.post("/extract", files={"file": ("report.pdf", content)}, data=data)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_extract(table_pdf):
    response = upload(table_pdf.read_bytes())
    assert response.status_code == 200
    assert response.json() == [
        {"page": 1, "index": 1, "rows": ROWS, "strategy": "lines"},
        {"page": 2, "index": 1, "rows": ROWS, "strategy": "lines"},
    ]


def test_pages_and_strategy(table_pdf, borderless_pdf):
    tables = upload(table_pdf.read_bytes(), pages="2").json()
    assert [table["page"] for table in tables] == [2]
    (table,) = upload(borderless_pdf.read_bytes(), strategy="text").json()
    assert table["rows"] == BORDERLESS_ROWS


def test_pdf_without_tables(no_tables_pdf):
    response = upload(no_tables_pdf.read_bytes())
    assert response.status_code == 200
    assert response.json() == []


def test_csv_with_one_table(merged_pdf):
    response = upload(merged_pdf.read_bytes(), format="csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["content-disposition"].endswith("''report-p1-t1.csv")
    assert response.text == "Region,Sales,\n,Q1,Q2\nNorth,10,12\n"


def test_csv_with_several_tables(two_tables_pdf):
    response = upload(two_tables_pdf.read_bytes(), format="csv")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"
    assert response.headers["content-disposition"].endswith("''report.zip")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert archive.namelist() == ["report-p1-t1.csv", "report-p1-t2.csv"]
        assert archive.read("report-p1-t1.csv") == b'Item,Qty\nApple,3\n"Pear, green",\n'


def test_csv_without_tables(no_tables_pdf):
    response = upload(no_tables_pdf.read_bytes(), format="csv")
    assert response.status_code == 404
    assert response.json() == {"detail": "no tables found"}


@pytest.mark.parametrize(
    ("pdf_name", "disposition"),
    [
        ("my report.pdf", "filename=\"my report.zip\"; filename*=UTF-8''my%20report.zip"),
        ("café.pdf", "filename=\"caf_.zip\"; filename*=UTF-8''caf%C3%A9.zip"),
        ('a"\r\nX-Evil: 1.pdf', "filename=\"a___X-Evil_ 1.zip\"; filename*=UTF-8''a%22"),
        ("../../up.pdf", "filename=\"up.zip\"; filename*=UTF-8''up.zip"),
        ("C:\\docs\\up.pdf", "filename=\"up.zip\"; filename*=UTF-8''up.zip"),
    ],
)
def test_csv_file_names_are_safe(pdf_name, disposition):
    tables = [Table(1, index, ROWS, "lines") for index in (1, 2)]
    response = api.csv_response(pdf_name, tables)
    header = response.headers["content-disposition"]
    assert header.startswith(f"attachment; {disposition}")
    assert "\r" not in header and "\n" not in header
    with zipfile.ZipFile(io.BytesIO(response.body)) as archive:
        assert not any("/" in name or "\\" in name for name in archive.namelist())


def test_unknown_format(table_pdf):
    assert upload(table_pdf.read_bytes(), format="xml").status_code == 422


@pytest.mark.parametrize("content", [b"", b"not a pdf", b"%PDF-1.4\ntruncated"])
def test_unreadable_file(content):
    response = upload(content)
    assert response.status_code == 422
    assert response.json() == {"detail": "cannot read the file, is it a valid PDF?"}


def test_encrypted_pdf(encrypted_pdf):
    response = upload(encrypted_pdf.read_bytes())
    assert response.status_code == 422
    assert "needs a password" in response.json()["detail"]


@pytest.mark.parametrize(
    ("option", "message"),
    [({"pages": "9"}, "outside the document"), ({"strategy": "magic"}, "unknown strategy")],
)
def test_invalid_options(table_pdf, option, message):
    response = upload(table_pdf.read_bytes(), **option)
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_upload_limit(monkeypatch):
    monkeypatch.setattr(api, "MAX_UPLOAD_MB", 1)
    monkeypatch.setattr(api, "extract_tables", lambda *args: [])
    assert upload(b"x" * api.MEGABYTE).status_code == 200
    response = upload(b"x" * (api.MEGABYTE + 1))
    assert response.status_code == 413
    assert response.json() == {"detail": "the PDF is larger than the limit of 1 MB"}


def test_oversized_body_is_not_read_to_the_end(monkeypatch):
    monkeypatch.setattr(api, "MAX_UPLOAD_MB", 1)
    start = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
    chunks = [start] + [b"x" * api.MEGABYTE] * 50
    responses = []

    async def receive():
        return {"type": "http.request", "body": chunks.pop(0), "more_body": True}

    async def send(message):
        responses.append(message)

    # Call the app directly, because TestClient reads the whole body before sending it
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/extract",
        "query_string": b"",
        "headers": [(b"content-type", b"multipart/form-data; boundary=b")],
    }
    asyncio.run(api.app(scope, receive, send))
    assert responses[0]["status"] == 413
    assert len(chunks) > 45


@pytest.mark.parametrize("error", [None, ValueError("bad")])
def test_extraction_thread_and_file_cleanup(monkeypatch, error):
    seen = {}

    def fake_extract(file, pages, strategy):
        seen.update(file=file, thread=threading.current_thread(), open=not file.closed)
        if error:
            raise error
        return []

    async def loop_thread():
        return threading.current_thread()

    monkeypatch.setattr(api, "extract_tables", fake_extract)
    with TestClient(api.app) as running:
        assert running.post("/extract", files={"file": b"x"}).status_code == (422 if error else 200)
        assert seen["thread"] is not running.portal.call(loop_thread)
    assert seen["open"]
    assert seen["file"].closed  # closing a temporary file removes it
