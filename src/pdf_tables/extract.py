"""Table extraction, shared by the CLI and the API."""

import re
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from typing import BinaryIO

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.page import Page
from pdfplumber.utils.exceptions import PdfminerException

from pdf_tables import lattice

STRATEGIES = ("auto", "lines", "lattice", "text")
MAX_EMPTY_SHARE = 0.5  # `auto` distrusts tables with more empty cells than this


@dataclass(frozen=True)
class Table:
    page: int  # 1-based page number
    index: int  # 1-based position of the table on its page
    rows: list[list[str]]
    strategy: str  # the one that found the table, never "auto"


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


def read_page(page: Page, strategy: str) -> list[list[list[str]]]:
    """Return the normalized rows of every table one strategy finds on a page."""
    if strategy == "lattice":
        tables = lattice.read_tables(page)
    else:  # the other names match pdfplumber's own strategies
        settings = {"vertical_strategy": strategy, "horizontal_strategy": strategy}
        tables = page.extract_tables(settings)
    return [rows for rows in map(normalize_rows, tables) if rows]


def read_page_auto(page: Page) -> tuple[str, list[list[list[str]]]]:
    """Return the first strategy with a usable table on the page, and all tables it found.

    If there is none, ruled tables are returned anyway: the lines show that they are tables. A
    doubtful `text` result is dropped, because it is usually a paragraph.
    """
    fallback = ("lines", [])
    for strategy in ("lines", "lattice"):
        tables = read_page(page, strategy)
        if any(map(is_usable, tables)):
            return strategy, tables
        if not fallback[1]:
            fallback = (strategy, tables)

    # Columns inferred from a paragraph cut through words, those of a real table do not
    words = {word["text"] for word in page.extract_words()}
    tables = [
        rows
        for rows in read_page(page, "text")
        if is_usable(rows) and words.issuperset(" ".join(map(" ".join, rows)).split())
    ]
    return ("text", tables) if tables else fallback


def is_usable(rows: list[list[str]]) -> bool:
    """Whether a table has two or more rows and columns, and enough of its cells have text."""
    cells = [cell for row in rows for cell in row]
    return len(rows) > 1 and len(rows[0]) > 1 and cells.count("") <= MAX_EMPTY_SHARE * len(cells)


def extract_tables(
    path: str | Path | BinaryIO, pages: str | None = None, strategy: str = "auto"
) -> list[Table]:
    """Return every table found, in page order, with normalized rows.

    `path` can also be a binary file object, which is left open.

    Empty cells become "". Tables without any text are skipped.

    `pages` limits extraction to 1-based pages, for example "1,3-5". Malformed ranges and
    pages outside the document raise ValueError.

    `strategy` is "lines" for tables with ruling lines, "lattice" for ruled tables with merged
    cells, or "text" to infer rows and columns from word alignment. "auto" tries them in that order
    on each page and keeps the first usable result. Anything else raises ValueError.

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
            if strategy == "auto":
                used, found = read_page_auto(page)
            else:
                used, found = strategy, read_page(page, strategy)
            for index, rows in enumerate(found, start=1):
                tables.append(Table(page.page_number, index, rows, used))
        return tables
