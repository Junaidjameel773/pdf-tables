import pdfplumber
import pytest
from conftest import MERGED_ROWS, ROWS, new_pdf, save

from pdf_tables import Table, extract_tables
from pdf_tables.lattice import TOLERANCE, find_grids, read_tables


@pytest.fixture
def grids(tmp_path):
    """Draw lines given as (x0, y0, x1, y1) in points and return the grids found on the page."""

    def draw(*lines):
        pdf = new_pdf(unit="pt")
        for line in lines:
            pdf.line(*line)
        with pdfplumber.open(save(pdf, tmp_path / "lines.pdf")) as document:
            return find_grids(document.pages[0])

    return draw


def box(x0, y0, x1, y1):
    return [(x0, y0, x1, y0), (x0, y1, x1, y1), (x0, y0, x0, y1), (x1, y0, x1, y1)]


def test_grid_boundaries(grids):
    (grid,) = grids(*box(100, 100, 300, 160), (180, 100, 180, 160), (100, 130, 300, 130))
    assert grid.columns == pytest.approx([100, 180, 300])
    assert grid.rows == pytest.approx([100, 130, 160])
    assert grid.bbox == pytest.approx((100, 100, 300, 160))


def test_partial_lines_are_boundaries(grids):
    """A line that stops at a merged cell still separates the other rows."""
    (grid,) = grids(*box(100, 100, 300, 160), (200, 130, 200, 160), (100, 130, 300, 130))
    assert grid.columns == pytest.approx([100, 200, 300])


def test_two_tables_on_one_page(two_tables_pdf):
    with pdfplumber.open(two_tables_pdf) as pdf:
        first, second = find_grids(pdf.pages[0])
    assert (len(first.columns), len(first.rows)) == (3, 4)
    assert (len(second.columns), len(second.rows)) == (3, 5)
    assert first.bbox[3] < second.bbox[1]


def test_side_by_side_tables(grids):
    left, right = grids(*box(300, 100, 400, 150), *box(100, 100, 200, 150))
    assert (left.bbox[0], right.bbox[0]) == pytest.approx((100, 300))


def test_gaps_and_offsets_within_tolerance(grids):
    slack = TOLERANCE - 1
    (grid,) = grids(
        (100, 100, 190, 100),
        (190 + slack, 100 + slack, 300, 100 + slack),  # broken and shifted top line
        (100, 160, 300, 160),
        (100, 100 + slack, 100, 160 - slack),  # stops short of both lines
        (300, 100, 300, 160),
    )
    assert grid.columns == pytest.approx([100, 300])
    assert grid.rows == pytest.approx([101, 160])


def test_gap_beyond_tolerance_leaves_the_box_open(grids):
    gap = TOLERANCE + 2
    top, bottom, left, _ = box(100, 100, 300, 160)
    assert grids(top, bottom, left, (300 + gap, 100, 300 + gap, 160)) == []


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param([], id="blank"),
        pytest.param([(100, 100, 300, 100)], id="underline"),
        pytest.param([(100, 100, 300, 100), (100, 120, 300, 120)], id="parallel"),
        pytest.param([(100, 100, 300, 100), (200, 50, 200, 150)], id="cross"),
        pytest.param([(100, 100, 300, 160)], id="diagonal"),
    ],
)
def test_isolated_lines_are_not_a_grid(grids, lines):
    assert grids(*lines) == []


def test_loose_line_touching_a_table_is_ignored(grids):
    (grid,) = grids(*box(100, 100, 300, 160), (300, 130, 400, 130))
    assert grid.rows == pytest.approx([100, 160])


def test_merged_cells(merged_pdf):
    assert extract_tables(merged_pdf, strategy="lattice") == [Table(1, 1, MERGED_ROWS)]


def test_simple_table_matches_lines_strategy(table_pdf):
    tables = extract_tables(table_pdf, strategy="lattice")
    assert [table.rows for table in tables] == [ROWS, ROWS]
    assert tables == extract_tables(table_pdf, strategy="lines")


def test_block_spanning_rows_and_columns(tmp_path):
    """A 2x2 merge keeps all its lines of text, in reading order, at its top-left position."""
    pdf = new_pdf(unit="pt")
    for line in [*box(100, 100, 400, 190), (100, 160, 400, 160), (300, 100, 300, 190)]:
        pdf.line(*line)
    pdf.line(300, 130, 400, 130)
    pdf.line(200, 160, 200, 190)
    for x, y, text in [(190, 120, "big cell"), (110, 150, "second line"), (310, 120, "a")]:
        pdf.text(x, y, text)
    for x, y, text in [(310, 150, "b"), (110, 180, "c"), (210, 180, "d"), (310, 180, "e")]:
        pdf.text(x, y, text)
    pdf.text(100, 300, "outside")
    (table,) = extract_tables(save(pdf, tmp_path / "block.pdf"), strategy="lattice")
    assert table.rows == [["big cell second line", "", "a"], ["", "", "b"], ["c", "d", "e"]]


def test_word_goes_to_the_cell_around_its_centre(tmp_path):
    pdf = new_pdf(unit="pt")
    for line in [*box(100, 100, 300, 130), (200, 100, 200, 130)]:
        pdf.line(*line)
    pdf.text(190, 120, "overflowing")
    (grid_table,) = extract_tables(save(pdf, tmp_path / "centre.pdf"), strategy="lattice")
    assert grid_table.rows == [["overflowing"]]
    with pdfplumber.open(tmp_path / "centre.pdf") as document:
        assert read_tables(document.pages[0]) == [[["", " overflowing"]]]
