import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from pdf_tables import Table, extract_tables
from pdf_tables.api import app
from pdf_tables.cli import main

ROWS = [["Item", "Qty"], ["Apple", "3"], ["Pear, green", ""]]


@pytest.fixture
def table_pdf(tmp_path):
    """A two-page PDF with the same ruled table on each page."""
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for _ in range(2):
        pdf.add_page()
        with pdf.table() as table:
            for row in ROWS:
                table.row(row)
    path = tmp_path / "tables.pdf"
    pdf.output(str(path))
    return path


def test_extract_tables(table_pdf):
    assert extract_tables(table_pdf) == [Table(1, 1, ROWS), Table(2, 1, ROWS)]


def test_cli_csv(table_pdf, capsys):
    assert main([str(table_pdf)]) == 0
    block = 'Item,Qty\nApple,3\n"Pear, green",\n'
    assert capsys.readouterr().out == f"{block}\n{block}"


def test_cli_json(table_pdf, capsys):
    assert main([str(table_pdf), "--format", "json"]) == 0
    tables = json.loads(capsys.readouterr().out)
    assert tables[0] == {"page": 1, "index": 1, "rows": ROWS}


def test_cli_unreadable_file(tmp_path, capsys):
    bad = tmp_path / "bad.pdf"
    bad.write_text("not a pdf")
    assert main([str(bad)]) == 1
    assert main([str(tmp_path / "missing.pdf")]) == 1
    assert "error: cannot read" in capsys.readouterr().err


def test_health():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
