from conftest import BORDERLESS_ROWS, ROWS
from fastapi.testclient import TestClient

from pdf_tables import api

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
