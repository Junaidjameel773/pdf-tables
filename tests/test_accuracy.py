"""Accuracy of every strategy on every kind of table. Run with -s to see all scores."""

import pytest
from conftest import BORDERLESS_ROWS, MERGED_ROWS, ROWS

from pdf_tables import extract_tables

EXPECTED = {
    "table_pdf": [ROWS, ROWS],
    "merged_pdf": [MERGED_ROWS],
    "borderless_pdf": [BORDERLESS_ROWS],
    "two_tables_pdf": [ROWS, BORDERLESS_ROWS],
    "mixed_pdf": [ROWS, BORDERLESS_ROWS],
}


def cells(tables):
    """Map (table, row, column) to the text of each cell."""
    return {
        (t, r, c): text
        for t, rows in enumerate(tables)
        for r, row in enumerate(rows)
        for c, text in enumerate(row)
    }


def accuracy(expected, found):
    """Share of cells with the right text in the right place. Missing and extra cells count."""
    expected, found = cells(expected), cells(found)
    matching = expected.items() & found.items()
    return len(matching) / len(expected.keys() | found.keys())


@pytest.mark.parametrize(
    ("found", "share"),
    [
        pytest.param([[["a", "b"], ["c", ""]]], 1, id="same"),
        pytest.param([[["a", "b"], ["c", "x"]]], 3 / 4, id="wrong-text"),
        pytest.param([[["a", "b"]]], 2 / 4, id="missing-row"),
        pytest.param([[["a", "b", ""], ["c", "", ""]]], 4 / 6, id="extra-column"),
        pytest.param([[["", "a", "b"], ["", "c", ""]]], 0, id="shifted"),
        pytest.param([[["a", "b"], ["c", ""]], [["d"]]], 4 / 5, id="extra-table"),
        pytest.param([], 0, id="nothing"),
    ],
)
def test_accuracy_score(found, share):
    assert accuracy([[["a", "b"], ["c", ""]]], found) == pytest.approx(share)


def limitation(fixture, strategy, reason):
    # strict: when a limitation is fixed, the test fails until the mark is removed
    mark = pytest.mark.xfail(reason=reason, raises=AssertionError, strict=True)
    return pytest.param(fixture, strategy, 1, marks=mark)


@pytest.mark.parametrize(
    ("fixture", "strategy", "threshold"),
    [
        ("table_pdf", "auto", 1),
        ("table_pdf", "lines", 1),
        ("table_pdf", "lattice", 1),
        limitation("table_pdf", "text", "a column with few words is not detected"),
        ("merged_pdf", "auto", 1),
        ("merged_pdf", "lines", 1),
        ("merged_pdf", "lattice", 1),
        limitation("merged_pdf", "text", "word alignment cannot see merged cells"),
        ("borderless_pdf", "auto", 1),
        limitation("borderless_pdf", "lines", "there are no lines to follow"),
        limitation("borderless_pdf", "lattice", "there are no lines to follow"),
        ("borderless_pdf", "text", 1),
        ("two_tables_pdf", "auto", 1),
        ("two_tables_pdf", "lines", 1),
        ("two_tables_pdf", "lattice", 1),
        limitation("two_tables_pdf", "text", "tables with aligned columns are joined"),
        limitation("mixed_pdf", "auto", "one strategy is used for the whole page"),
        limitation("mixed_pdf", "lines", "the second table has no lines to follow"),
        limitation("mixed_pdf", "lattice", "the second table has no lines to follow"),
        limitation("mixed_pdf", "text", "tables with aligned columns are joined"),
    ],
)
def test_accuracy(request, fixture, strategy, threshold):
    path = request.getfixturevalue(fixture)
    found = [table.rows for table in extract_tables(path, strategy=strategy)]
    score = accuracy(EXPECTED[fixture], found)
    print(f"{fixture} with {strategy}: {score:.0%} of cells match")
    assert score >= threshold, f"{score:.0%} of cells match, expected at least {threshold:.0%}"
