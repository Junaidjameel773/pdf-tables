import csv
import json

import pytest
from fastapi.testclient import TestClient
from fpdf import FPDF

from pdf_tables import Table, extract_tables
from pdf_tables.api import app
from pdf_tables.cli import main, to_csv, write_files
from pdf_tables.extract import normalize_rows, select_pages

ROWS = [["Item", "Qty"], ["Apple", "3"], ["Pear, green", ""]]
BORDERLESS_ROWS = [["Item", "Qty"], ["Apple", "3"], ["Pear", "5"], ["Plum", "8"]]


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


@pytest.mark.parametrize(
    ("spec", "expected"),
    [("2", [2]), ("1,3-5", [1, 3, 4, 5]), (" 4 - 5 , 1", [1, 4, 5]), ("2-3,3,2", [2, 3])],
)
def test_select_pages(spec, expected):
    assert select_pages(spec, 5) == expected


@pytest.mark.parametrize("spec", ["", "a", "1,", "-2", "1-", "3-1", "0", "6", "4-6"])
def test_select_pages_rejects_invalid_input(spec):
    with pytest.raises(ValueError, match="page range"):
        select_pages(spec, 5)


def test_cli_pages(table_pdf, capsys):
    assert main([str(table_pdf), "--format", "json", "--pages", "2"]) == 0
    assert [table["page"] for table in json.loads(capsys.readouterr().out)] == [2]


@pytest.mark.parametrize("spec", ["x", "3"])
def test_cli_invalid_pages(table_pdf, capsys, spec):
    assert main([str(table_pdf), "--pages", spec]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("error: ")


@pytest.fixture
def borderless_pdf(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    with pdf.table(borders_layout="NONE") as table:
        for row in BORDERLESS_ROWS:
            table.row(row)
    path = tmp_path / "borderless.pdf"
    pdf.output(str(path))
    return path


def test_text_strategy(borderless_pdf, capsys):
    assert extract_tables(borderless_pdf) == []
    assert main([str(borderless_pdf), "--format", "json", "--strategy", "text"]) == 0
    (table,) = json.loads(capsys.readouterr().out)
    assert table["rows"] == BORDERLESS_ROWS


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        pytest.param([["a\nb", " c \t d "]], [["a b", "c d"]], id="whitespace"),
        pytest.param([["a", "b"], [None, " "], ["c", ""]], [["a", "b"], ["c", ""]], id="empty-row"),
        pytest.param([["a", None, "b"], ["", "\n", "c"]], [["a", "b"], ["", "c"]], id="empty-col"),
        pytest.param([["a"], ["b", "c"]], [["a", ""], ["b", "c"]], id="uneven-rows"),
        pytest.param([[None, ""], [" "]], [], id="all-empty"),
        pytest.param([], [], id="no-rows"),
    ],
)
def test_normalize_rows(rows, expected):
    assert normalize_rows(rows) == expected


def test_tables_without_text_are_skipped(tmp_path):
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    for rows in ([["", ""], ["", ""]], ROWS):
        with pdf.table() as table:
            for row in rows:
                table.row(row)
        pdf.ln(20)
    path = tmp_path / "blank.pdf"
    pdf.output(str(path))
    assert extract_tables(path) == [Table(1, 1, ROWS)]


def test_unknown_strategy(table_pdf, capsys):
    with pytest.raises(ValueError, match="unknown strategy 'magic'"):
        extract_tables(table_pdf, strategy="magic")
    with pytest.raises(SystemExit):
        main([str(table_pdf), "--strategy", "magic"])
    assert "invalid choice: 'magic'" in capsys.readouterr().err


def test_output_dir_csv(table_pdf, tmp_path):
    out = tmp_path / "new" / "out"
    assert main([str(table_pdf), "--output-dir", str(out)]) == 0
    assert sorted(path.name for path in out.iterdir()) == ["tables-p1-t1.csv", "tables-p2-t1.csv"]
    with open(out / "tables-p1-t1.csv", encoding="utf-8", newline="") as file:
        assert list(csv.reader(file)) == ROWS


def test_output_dir_json(table_pdf, tmp_path):
    out = tmp_path / "out"
    assert main([str(table_pdf), "--format", "json", "--output-dir", str(out)]) == 0
    assert [path.name for path in out.iterdir()] == ["tables.json"]
    tables = json.loads((out / "tables.json").read_text(encoding="utf-8"))
    assert [table["rows"] for table in tables] == [ROWS, ROWS]


def test_output_dir_keeps_existing_files_without_force(table_pdf, tmp_path, capsys):
    existing = tmp_path / "tables-p2-t1.csv"
    existing.write_text("keep me")
    args = [str(table_pdf), "--output-dir", str(tmp_path)]
    assert main(args) == 1
    assert "tables-p2-t1.csv already exists, use --force" in capsys.readouterr().err
    assert existing.read_text() == "keep me"
    assert not (tmp_path / "tables-p1-t1.csv").exists()

    assert main([*args, "--force"]) == 0
    assert existing.read_text().startswith("Item,Qty")


def test_csv_files_round_trip(tmp_path):
    rows = [["naïve ☕", 'say "hi"'], ["two\nlines", "a,b"], ["win\r\ndows", ""]]
    write_files(tmp_path, {"t.csv": to_csv(Table(1, 1, rows))}, force=False)
    with open(tmp_path / "t.csv", encoding="utf-8", newline="") as file:
        assert list(csv.reader(file)) == rows


def test_output_dir_is_a_file(table_pdf, capsys):
    assert main([str(table_pdf), "--output-dir", str(table_pdf)]) == 1
    assert "error: cannot write to" in capsys.readouterr().err


def test_health():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
