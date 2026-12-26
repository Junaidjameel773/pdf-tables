# Usage guide

Worked examples for the command line, the HTTP API and LLM cleanup. The [README](../README.md) is the
reference for all options.

To follow along, install the project and create the example PDFs in `data/`:

```console
$ uv run python docs/make_sample.py
data/report.pdf
data/mixed.pdf
data/scan.pdf
data/encrypted.pdf
```

`report.pdf` has three pages: a ruled table, a ruled table with merged cells, and a table without
ruling lines.

## Extract everything

```console
$ uv run pdf-tables data/report.pdf
Item,Qty
Apple,3
"Pear, green",5

Region,Sales,
,Q1,Q2
North,10,12

City,Stores
Lahore,4
Karachi,7
Multan,2
```

Tables are separated by a blank line. Use `--format json` to also get the page, the position on the
page and the strategy that found each table.

## Select pages

Pages are numbered from 1. Combine single pages and ranges with commas, such as `1,3-5`.

```console
$ uv run pdf-tables data/report.pdf --pages 3
City,Stores
Lahore,4
Karachi,7
Multan,2
$ uv run pdf-tables data/report.pdf --pages 9
error: page range '9' is outside the document (1-3)
```

## Choose a strategy

Start with the default, `auto`, which picks a strategy for each page. Choose one yourself if the
result is wrong:

| The table has | Use |
| --- | --- |
| Lines around every cell | `--strategy lines` |
| Lines, with cells that span rows or columns | `--strategy lattice` |
| No lines, only aligned text | `--strategy text` with `--pages` |

With `lattice`, the text of a merged cell goes to its top-left position and the rest stays empty:

```console
$ uv run pdf-tables data/report.pdf --pages 2 --strategy lattice
Region,Sales,
,Q1,Q2
North,10,12
```

`text` can mistake paragraphs for tables, so limit it to the pages that need it:

```console
$ uv run pdf-tables data/report.pdf --pages 3 --strategy text
City,Stores
Lahore,4
Karachi,7
Multan,2
```

## Write files

`--output-dir` writes one CSV file per table and prints the paths. Existing files are only replaced
with `--force`.

```console
$ uv run pdf-tables data/report.pdf --pages 1-2 --output-dir data/out
data/out/report-p1-t1.csv
data/out/report-p2-t1.csv
$ uv run pdf-tables data/report.pdf --pages 1 --output-dir data/out
error: cannot write to data/out: report-p1-t1.csv already exists, use --force to overwrite
$ uv run pdf-tables data/report.pdf --pages 1 --output-dir data/out --force
data/out/report-p1-t1.csv
```

JSON goes to a single file:

```console
$ uv run pdf-tables data/report.pdf --format json --output-dir data/out
data/out/report.json
```

## Use the HTTP API

Start the server, then send requests from a second terminal:

```bash
uv run uvicorn pdf_tables.api:app
```

The form fields `pages` and `strategy` work like the command line options:

```console
$ curl -F file=@data/report.pdf -F pages=1 http://127.0.0.1:8000/extract
[{"page":1,"index":1,"rows":[["Item","Qty"],["Apple","3"],["Pear, green","5"]],"strategy":"lines"}]
$ curl -F file=@data/report.pdf -F pages=2 -F format=csv http://127.0.0.1:8000/extract
Region,Sales,
,Q1,Q2
North,10,12
$ curl -F file=@data/report.pdf -F pages=9 http://127.0.0.1:8000/extract
{"detail":"page range '9' is outside the document (1-3)"}
```

With `format=csv`, several tables are returned as a zip. This saves it as `report.zip`:

```bash
curl -F file=@data/report.pdf -F format=csv -OJ http://127.0.0.1:8000/extract
```

## Clean up messy tables with an LLM

If cells come out split or in the wrong column, first try another strategy. If that does not help,
`--llm-cleanup` asks the Claude API to repair them. This sends the rows of every table with an empty
cell to Anthropic and is billed to your key. See [LLM cleanup](../README.md#llm-cleanup) for what is
sent and how responses are checked.

```bash
uv sync --extra llm
export PDF_TABLES_LLM_API_KEY=...
uv run pdf-tables data/report.pdf --pages 2 --llm-cleanup
```

The HTTP API does not offer LLM cleanup.

## Troubleshooting

### Scanned PDFs

A scan is an image without text, so no table is found:

```console
$ uv run pdf-tables data/scan.pdf --format json
[]
```

If you cannot select the text in a PDF viewer, add a text layer with an OCR tool such as
[OCRmyPDF](https://ocrmypdf.readthedocs.io/) and extract from its output.

### Encrypted PDFs

```console
$ uv run pdf-tables data/encrypted.pdf
error: the PDF is encrypted and needs a password
```

There is no password option. Save a copy without a password, for example with
[qpdf](https://qpdf.readthedocs.io/), and use that.

### Borderless PDFs

`auto` uses one strategy per page, so a table without lines is missed if the page also has a ruled
table. `mixed.pdf` has both, and only the ruled one is found:

```console
$ uv run pdf-tables data/mixed.pdf
Item,Qty
Apple,3
"Pear, green",5
```

`--strategy text` ignores the lines and reads the whole page by alignment. Tables on the same page can
end up joined, as here:

```console
$ uv run pdf-tables data/mixed.pdf --strategy text
Item,Qty
Apple,3
"Pear, green",5
City,Stores
Lahore,4
Karachi,7
Multan,2
```

`auto` also drops a table without lines if it has many empty cells or if a column boundary would cut
through a word. `--strategy text` returns those too, so check the result.
