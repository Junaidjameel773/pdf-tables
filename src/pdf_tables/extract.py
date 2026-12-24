"""Table extraction, shared by the CLI and the API."""

import re
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from pdf_tables import lattice

STRATEGIES = ("lines", "lattice", "text")


@dataclass(frozen=True)
class Table:
    page: int  # 1-based page number
    index: int  # 1-based position of the table on its page
    rows: list[list[str]]


def select_pages(spec: str, page_count: int) -> list[int]:
    """Turn a spec such as "1,3-5" into sorted, unique 1-based page numbers."""
    selected: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        match = re.fullmatch(r"(\d+)(?:\s*-\s*(\d+))?", part, re.ASCII)
        if not match:
            raise ValueError(f"invalid page range {part!r}, expected values such as 1,3-5")
        first, last = int(match[1]), int(match[2] or match[1])
        if first > last:
            raise ValueError(f"invalid page range {part!r}, start is after end")
        if first < 1 or last > page_count:
            raise ValueError(f"page range {part!r} is outside the document (1-{page_count})")
        selected.update(range(first, last + 1))
    return sorted(selected)


def normalize_rows(rows: list[list[str | None]]) -> list[list[str]]:
    """Collapse whitespace in cells, drop empty rows and columns, pad rows to equal length."""
    cleaned = [[" ".join((cell or "").split()) for cell in row] for row in rows]
    columns = [column for column in zip_longest(*cleaned, fillvalue="") if any(column)]
    return [list(row) for row in zip(*columns, strict=True) if any(row)]


def read_page(page: Page, strategy: str) -> list[list[list[str | None]]]:
    """Return the raw rows of every table one strategy finds on a page."""
    if strategy == "lattice":
        return lattice.read_tables(page)
    # The other names match pdfplumber's own strategies
    return page.extract_tables({"vertical_strategy": strategy, "horizontal_strategy": strategy})


def extract_tables(
    path: str | Path, pages: str | None = None, strategy: str = "lines"
) -> list[Table]:
    """Return every table found, in page order, with normalized rows.

    Empty cells become "". Tables without any text are skipped.

    `pages` limits extraction to 1-based pages, for example "1,3-5". Malformed ranges and
    pages outside the document raise ValueError.

    `strategy` is "lines" for tables with ruling lines, "lattice" for ruled tables with merged
    cells, or "text" to infer rows and columns from word alignment. Anything else raises ValueError.

    A PDF that needs a password raises ValueError.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}, expected one of: {', '.join(STRATEGIES)}")
    try:
        pdf = pdfplumber.open(path)
    except PdfminerException as exc:
        if exc.args and isinstance(exc.args[0], PDFPasswordIncorrect):
            raise ValueError("the PDF is encrypted and needs a password") from exc
        raise
    with pdf:
        selected = pdf.pages
        if pages is not None:
            selected = [pdf.pages[number - 1] for number in select_pages(pages, len(pdf.pages))]
        tables = []
        for page in selected:
            normalized = (normalize_rows(rows) for rows in read_page(page, strategy))
            for index, rows in enumerate(filter(None, normalized), start=1):
                tables.append(Table(page.page_number, index, rows))
        return tables
