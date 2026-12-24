import pytest
from conftest import BORDERLESS_ROWS, MERGED_ROWS, ROWS, add_table, new_pdf, save

from pdf_tables import Table, extract, extract_tables

PROSE = (
    "The committee met on Tuesday to review the annual report and its findings. Several members "
    "asked for more detail about the budget, which had grown by a fifth since last year. After a "
    "long discussion the chair proposed that a smaller group should study the figures and return "
    "with a recommendation before the end of the month. Nobody objected to this."
)
USABLE = [["a", "b"], ["c", "d"]]
SPARSE = [["a", "", ""], ["", "", "b"]]


@pytest.mark.parametrize(
    ("fixture", "rows", "strategy"),
    [
        ("table_pdf", ROWS, "lines"),
        ("merged_pdf", MERGED_ROWS, "lines"),  # pdfplumber copes with simple merges
        ("borderless_pdf", BORDERLESS_ROWS, "text"),
    ],
)
def test_auto_picks_a_suitable_strategy(request, fixture, rows, strategy):
    table = extract_tables(request.getfixturevalue(fixture))[0]
    assert table == Table(1, 1, rows, strategy)


def test_strategy_is_chosen_per_page(tmp_path):
    pdf = new_pdf()
    add_table(pdf, ROWS)
    pdf.add_page()
    add_table(pdf, BORDERLESS_ROWS, borders_layout="NONE")
    tables = extract_tables(save(pdf, tmp_path / "mixed.pdf"))
    assert [(table.page, table.strategy) for table in tables] == [(1, "lines"), (2, "text")]


@pytest.mark.parametrize("align", ["L", "J"])
def test_paragraphs_are_not_tables(tmp_path, align):
    pdf = new_pdf()
    for _ in range(3):
        pdf.multi_cell(0, text=PROSE, align=align, new_x="LMARGIN", new_y="NEXT")
    path = save(pdf, tmp_path / "prose.pdf")
    assert extract_tables(path, strategy="text") != []
    assert extract_tables(path) == []


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        pytest.param({"lines": [USABLE], "lattice": [USABLE]}, ("lines", [USABLE]), id="lines"),
        pytest.param({"lines": [SPARSE], "lattice": [USABLE]}, ("lattice", [USABLE]), id="lattice"),
        pytest.param({"lattice": [SPARSE]}, ("lattice", [SPARSE]), id="ruled-fallback"),
        pytest.param({"lines": [SPARSE, USABLE]}, ("lines", [SPARSE, USABLE]), id="keeps-all"),
        pytest.param({"text": [SPARSE]}, ("lattice", []), id="no-text-fallback"),
    ],
)
def test_order_and_fallback(monkeypatch, results, expected):
    class Page:
        def extract_words(self):
            return [{"text": text} for text in "abcd"]

    monkeypatch.setattr(extract, "read_page", lambda page, strategy: results.get(strategy, []))
    assert extract.read_page_auto(Page()) == expected


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        (USABLE, True),
        ([["a", ""], ["", "b"]], True),  # exactly half empty
        (SPARSE, False),
        ([["a", "b"]], False),
        ([["a"], ["b"]], False),
    ],
)
def test_is_usable(rows, expected):
    assert extract.is_usable(rows) is expected
