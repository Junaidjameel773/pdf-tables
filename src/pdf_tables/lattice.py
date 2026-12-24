"""Read ruled tables, including merged cells, from the vector lines on a page."""

from bisect import bisect
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import product
from typing import NamedTuple

from pdfplumber.page import Page

# In points (1/72 inch). Lines this close count as one line, gaps this small are closed, and
# lines that miss each other by this much still cross.
TOLERANCE = 3.0


class Segment(NamedTuple):
    vertical: bool
    position: float  # x of a vertical line, y of a horizontal one
    start: float
    end: float


@dataclass(frozen=True)
class Grid:
    """Boundaries of one table, in pdfplumber coordinates (y grows downwards)."""

    columns: list[float]  # x of every column boundary, left to right
    rows: list[float]  # y of every row boundary, top to bottom
    segments: frozenset[Segment]  # the lines themselves; one missing between cells merges them

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        """Left, top, right, bottom."""
        return self.columns[0], self.rows[0], self.columns[-1], self.rows[-1]

    def has_line(self, vertical: bool, position: float, at: float) -> bool:
        """Whether the boundary at `position` is drawn at the point `at` along it."""
        return any(
            segment.vertical == vertical
            and segment.position == position
            and segment.start <= at <= segment.end
            for segment in self.segments
        )


def read_tables(page: Page) -> list[list[list[str]]]:
    """Return the rows of every ruled table on the page."""
    words = page.extract_words()
    return [read_rows(grid, words) for grid in find_grids(page)]


def read_rows(grid: Grid, words: list[dict]) -> list[list[str]]:
    """Put each word in the cell around its centre; merged cells use their top-left position."""
    origins = merged_origins(grid)
    rows = [["" for _ in grid.columns[1:]] for _ in grid.rows[1:]]
    for word in words:
        row = bisect(grid.rows, (word["top"] + word["bottom"]) / 2) - 1
        column = bisect(grid.columns, (word["x0"] + word["x1"]) / 2) - 1
        if (row, column) in origins:
            row, column = origins[row, column]
            rows[row][column] += f" {word['text']}"
    return rows


def merged_origins(grid: Grid) -> dict[tuple[int, int], tuple[int, int]]:
    """Map every (row, column) to the first position of the cell it is part of."""
    last_row, last_column = len(grid.rows) - 2, len(grid.columns) - 2
    origins: dict[tuple[int, int], tuple[int, int]] = {}
    # Rows are visited top to bottom, so each merged cell is first reached at its origin
    for origin in product(range(last_row + 1), range(last_column + 1)):
        pending = [origin]
        while pending:
            row, column = cell = pending.pop()
            if cell in origins:
                continue
            origins[cell] = origin
            x = (grid.columns[column] + grid.columns[column + 1]) / 2
            y = (grid.rows[row] + grid.rows[row + 1]) / 2
            if column > 0 and not grid.has_line(True, grid.columns[column], y):
                pending.append((row, column - 1))
            if column < last_column and not grid.has_line(True, grid.columns[column + 1], y):
                pending.append((row, column + 1))
            if row > 0 and not grid.has_line(False, grid.rows[row], x):
                pending.append((row - 1, column))
            if row < last_row and not grid.has_line(False, grid.rows[row + 1], x):
                pending.append((row + 1, column))
    return origins


def find_grids(page: Page) -> list[Grid]:
    """Return the grid of every ruled table on the page, from top to bottom."""
    horizontal, vertical = [], []
    for edge in page.edges:
        if edge["orientation"] == "h":
            horizontal.append(Segment(False, edge["top"], edge["x0"], edge["x1"]))
        elif edge["orientation"] == "v":
            vertical.append(Segment(True, edge["x0"], edge["top"], edge["bottom"]))
    crossings = find_crossings(merge_segments(horizontal), merge_segments(vertical))

    grids = []
    while crossings:
        connected = set()
        pending = [next(iter(crossings))]
        while pending:
            segment = pending.pop()
            if segment not in connected:
                connected.add(segment)
                pending.extend(crossings.pop(segment))
        columns = sorted({segment.position for segment in connected if segment.vertical})
        rows = sorted({segment.position for segment in connected if not segment.vertical})
        grids.append(Grid(columns, rows, frozenset(connected)))
    return sorted(grids, key=lambda grid: (grid.rows[0], grid.columns[0]))


def merge_segments(segments: Iterable[Segment]) -> list[Segment]:
    """Join parallel segments that lie on the same line, then drop specks."""
    lines: list[list[Segment]] = []
    for segment in sorted(segments):
        # Compare with the first segment so that a run of close lines cannot chain together
        if lines and segment.position - lines[-1][0].position <= TOLERANCE:
            lines[-1].append(segment)
        else:
            lines.append([segment])

    merged = []
    for line in lines:
        position = sum(segment.position for segment in line) / len(line)
        spans: list[list[float]] = []
        for start, end in sorted((segment.start, segment.end) for segment in line):
            if spans and start - spans[-1][1] <= TOLERANCE:
                spans[-1][1] = max(spans[-1][1], end)
            else:
                spans.append([start, end])
        merged.extend(
            Segment(line[0].vertical, position, start, end)
            for start, end in spans
            if end - start > TOLERANCE
        )
    return merged


def find_crossings(
    horizontal: list[Segment], vertical: list[Segment]
) -> dict[Segment, set[Segment]]:
    """Map each segment to the ones it crosses, keeping only segments that can bound a cell."""
    crossings: dict[Segment, set[Segment]] = {segment: set() for segment in horizontal + vertical}
    for h in horizontal:
        for v in vertical:
            if (
                h.start - TOLERANCE <= v.position <= h.end + TOLERANCE
                and v.start - TOLERANCE <= h.position <= v.end + TOLERANCE
            ):
                crossings[h].add(v)
                crossings[v].add(h)

    # A side of a cell meets two other sides. Removing a loose line can loosen another one.
    while loose := [segment for segment, others in crossings.items() if len(others) < 2]:
        for segment in loose:
            for other in crossings.pop(segment):
                crossings[other].discard(segment)
    return crossings
