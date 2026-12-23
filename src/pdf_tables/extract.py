"""Table extraction built on pdfplumber."""

import re
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

STRATEGIES = ("lines", "text")  # names match pdfplumber's own strategies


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


def extract_tables(
    path: str | Path, pages: str | None = None, strategy: str = "lines"
) -> list[Table]:
    """Return every table pdfplumber finds, in page order. Empty cells become "".

    `pages` limits extraction to 1-based pages, for example "1,3-5". Malformed ranges and
    pages outside the document raise ValueError.

    `strategy` is "lines" for tables with ruling lines or "text" to infer rows and columns from
    word alignment. Anything else raises ValueError.
    """
    if strategy not in STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}, expected one of: {', '.join(STRATEGIES)}")
    settings = {"vertical_strategy": strategy, "horizontal_strategy": strategy}
    with pdfplumber.open(path) as pdf:
        selected = pdf.pages
        if pages is not None:
            selected = [pdf.pages[number - 1] for number in select_pages(pages, len(pdf.pages))]
        return [
            Table(page.page_number, index, [[cell or "" for cell in row] for row in rows])
            for page in selected
            for index, rows in enumerate(page.extract_tables(settings), start=1)
        ]
