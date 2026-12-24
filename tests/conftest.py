"""PDF fixtures, generated with fpdf2 so that no binary files are committed."""

import pytest
from fpdf import FPDF

ROWS = [["Item", "Qty"], ["Apple", "3"], ["Pear, green", ""]]
BORDERLESS_ROWS = [["Item", "Qty"], ["Apple", "3"], ["Pear", "5"], ["Plum", "8"]]
MERGED_ROWS = [["Region", "Sales", ""], ["", "Q1", "Q2"], ["North", "10", "12"]]


def new_pdf(unit="mm"):
    pdf = FPDF(unit=unit)
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    return pdf


def add_table(pdf, rows, **options):
    with pdf.table(**options) as table:
        for row in rows:
            table.row(row)


def save(pdf, path):
    pdf.output(str(path))
    return path


@pytest.fixture
def table_pdf(tmp_path):
    """Two pages with the same ruled table on each."""
    pdf = new_pdf()
    add_table(pdf, ROWS)
    pdf.add_page()
    add_table(pdf, ROWS)
    return save(pdf, tmp_path / "tables.pdf")


@pytest.fixture
def borderless_pdf(tmp_path):
    """One table without ruling lines."""
    pdf = new_pdf()
    add_table(pdf, BORDERLESS_ROWS, borders_layout="NONE")
    return save(pdf, tmp_path / "borderless.pdf")


@pytest.fixture
def merged_pdf(tmp_path):
    """A ruled table where "Region" spans two rows and "Sales" spans two columns."""
    pdf = new_pdf()
    with pdf.table(num_heading_rows=2) as table:
        header = table.row()
        header.cell("Region", rowspan=2)
        header.cell("Sales", colspan=2)
        table.row(["Q1", "Q2"])
        table.row(["North", "10", "12"])
    return save(pdf, tmp_path / "merged.pdf")


@pytest.fixture
def two_tables_pdf(tmp_path):
    """Two different ruled tables on one page."""
    pdf = new_pdf()
    add_table(pdf, ROWS)
    pdf.ln(20)
    add_table(pdf, BORDERLESS_ROWS)
    return save(pdf, tmp_path / "two.pdf")


@pytest.fixture
def mixed_pdf(tmp_path):
    """A ruled table and a table without ruling lines on one page."""
    pdf = new_pdf()
    add_table(pdf, ROWS)
    pdf.ln(20)
    add_table(pdf, BORDERLESS_ROWS, borders_layout="NONE")
    return save(pdf, tmp_path / "mixed.pdf")


@pytest.fixture
def no_tables_pdf(tmp_path):
    """One line of text and no table."""
    pdf = new_pdf()
    pdf.cell(text="Nothing tabular here.")
    return save(pdf, tmp_path / "plain.pdf")


@pytest.fixture
def encrypted_pdf(tmp_path):
    """A ruled table in a PDF that needs a password to open."""
    pdf = new_pdf()
    add_table(pdf, ROWS)
    pdf.set_encryption(owner_password="owner", user_password="user")
    return save(pdf, tmp_path / "encrypted.pdf")
