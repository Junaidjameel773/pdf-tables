"""Write the example PDFs used in usage.md to data/. Needs the dev dependencies."""

from pathlib import Path

from fpdf import FPDF
from PIL import Image

ITEMS = [["Item", "Qty"], ["Apple", "3"], ["Pear, green", "5"]]
CITIES = [["City", "Stores"], ["Lahore", "4"], ["Karachi", "7"], ["Multan", "2"]]


def new_pdf():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    return pdf


def add_table(pdf, rows, **options):
    with pdf.table(**options) as table:
        for row in rows:
            table.row(row)


def save(pdf, name):
    path = Path("data") / name
    path.parent.mkdir(exist_ok=True)
    pdf.output(str(path))
    print(path)


def main():
    report = new_pdf()
    add_table(report, ITEMS)  # page 1: ruling lines around every cell
    report.add_page()  # page 2: "Region" spans two rows and "Sales" spans two columns
    with report.table(num_heading_rows=2) as table:
        header = table.row()
        header.cell("Region", rowspan=2)
        header.cell("Sales", colspan=2)
        table.row(["Q1", "Q2"])
        table.row(["North", "10", "12"])
    report.add_page()  # page 3: no ruling lines
    add_table(report, CITIES, borders_layout="NONE")
    save(report, "report.pdf")

    mixed = new_pdf()  # a table with ruling lines above one without
    add_table(mixed, ITEMS)
    mixed.ln(20)
    add_table(mixed, CITIES, borders_layout="NONE")
    save(mixed, "mixed.pdf")

    scan = new_pdf()  # an image and no text, like the output of a scanner
    scan.image(Image.new("RGB", (400, 200), "gray"))
    save(scan, "scan.pdf")

    encrypted = new_pdf()
    add_table(encrypted, ITEMS)
    encrypted.set_encryption(owner_password="owner", user_password="user")
    save(encrypted, "encrypted.pdf")


if __name__ == "__main__":
    main()
