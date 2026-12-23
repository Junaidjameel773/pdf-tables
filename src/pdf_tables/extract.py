"""Table extraction built on pdfplumber."""

from dataclasses import dataclass
from pathlib import Path

import pdfplumber


@dataclass(frozen=True)
class Table:
    page: int  # 1-based page number
    index: int  # 1-based position of the table on its page
    rows: list[list[str]]


def extract_tables(path: str | Path) -> list[Table]:
    """Return every table pdfplumber finds, in page order. Empty cells become ""."""
    with pdfplumber.open(path) as pdf:
        return [
            Table(page.page_number, index, [[cell or "" for cell in row] for row in rows])
            for page in pdf.pages
            for index, rows in enumerate(page.extract_tables(), start=1)
        ]
