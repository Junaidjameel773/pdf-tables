"""Find table grids from the vector lines on a page."""

from collections.abc import Iterable
from dataclasses import dataclass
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

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        """Left, top, right, bottom."""
        return self.columns[0], self.rows[0], self.columns[-1], self.rows[-1]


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
        grids.append(Grid(columns, rows))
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
