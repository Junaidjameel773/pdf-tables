<div align="center">

# pdf-tables

**Extract tables from PDFs to CSV or JSON, from the command line or over HTTP.**

[![CI](https://github.com/Junaidjameel773/pdf-tables/actions/workflows/ci.yml/badge.svg)](https://github.com/Junaidjameel773/pdf-tables/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Status: active development](https://img.shields.io/badge/status-active%20development-orange)](#roadmap)

</div>

pdf-tables pulls tables out of text-based PDFs and returns plain rows. It starts with
[pdfplumber](https://github.com/jsvine/pdfplumber) and adds a Camelot-style lattice detector for
ruled tables with merged cells. An [optional LLM pass](#llm-cleanup) repairs tables that still come
out messy. It is off by default, so documents stay on your machine unless you enable it.

Scanned PDFs without a text layer are out of scope: run OCR on them first.

## Features

| Feature | Status |
| --- | --- |
| Table extraction with pdfplumber | Available |
| CLI with CSV and JSON output | Available |
| Health endpoint | Available |
| Page selection | Available |
| Text-based strategy for tables without ruling lines | Available |
| One CSV file per table | Available |
| Whitespace cleanup, empty rows and columns removed | Available |
| Lattice detection with merged cells | Available |
| Automatic strategy selection | Available |
| PDF upload endpoint with JSON and CSV responses | Available |
| Optional LLM cleanup fallback (command line) | Available |
| Docker image for the HTTP API | Available |
| Wheel and sdist attached to GitHub releases, from v0.3.0 | Available |

## Architecture

The dashed part is optional and only available from the command line.

```mermaid
flowchart LR
    PDF[PDF file] --> CLI[CLI]
    PDF --> API[FastAPI]
    CLI --> Core[extract_tables]
    API --> Core
    Core --> Plumber[pdfplumber]
    Core --> Lattice[Lattice detector]
    Plumber --> Rows[Table rows]
    Lattice --> Rows
    Rows -.-> LLM[Optional LLM cleanup]
    Rows --> Out[CSV or JSON]
    LLM -.-> Out
```

## Quick start

Requires [uv](https://docs.astral.sh/uv/), which installs a suitable Python if needed.

```bash
git clone https://github.com/Junaidjameel773/pdf-tables.git
cd pdf-tables
uv sync
uv run pdf-tables report.pdf --format json
```

## Configuration

No configuration is needed. These environment variables are optional and listed in
[.env.example](.env.example). To load them from a `.env` file, use `uv run --env-file .env ...`.

| Variable | Default | Purpose | Status |
| --- | --- | --- | --- |
| `PDF_TABLES_MAX_UPLOAD_MB` | `20` | Largest PDF the API accepts, in megabytes | Available |
| `PDF_TABLES_LLM_API_KEY` | empty | Claude API key, required by `--llm-cleanup` | Available |
| `PDF_TABLES_LLM_MODEL` | `claude-opus-5-6` | Claude model used by `--llm-cleanup` | Available |

## Usage

This section is the reference. The [usage guide](docs/usage.md) has worked examples and
troubleshooting for scanned, encrypted and borderless PDFs.

### Command line

```bash
uv run pdf-tables report.pdf                 # CSV, tables separated by a blank line
uv run pdf-tables report.pdf --format json
uv run pdf-tables report.pdf --pages 1,3-5   # only these pages, numbered from 1
uv run pdf-tables report.pdf --strategy lattice # ruled tables with merged cells
uv run pdf-tables report.pdf --strategy text # tables without ruling lines
uv run pdf-tables report.pdf --output-dir out # one CSV file per table
```

With `--output-dir`, CSV files are named `report-p1-t1.csv` (page 1, table 1) and JSON goes to a
single `report.json`. The directory is created if needed, and the written paths are printed. If any
of the files already exists, nothing is written unless you add `--force`.

| Strategy | How it finds tables |
| --- | --- |
| `auto` (default) | Tries the ones below in this order on each page and keeps the first usable result |
| `lines` | Ruling lines around cells |
| `lattice` | Ruling lines, where a missing line between two cells means they are merged: the text goes to the top-left position and the other positions stay empty |
| `text` | Word alignment, without lines. It can also pick up ordinary paragraphs, so combine it with `--pages` |

For `auto`, a result is usable if it has a table with at least two rows and two columns in which no
more than half of the cells are empty. A `text` table must also not split any word between columns,
which filters out most paragraphs. If nothing is usable, ruled tables are returned anyway and `text`
results are dropped, so try `--strategy text` if a table without lines is missing. One strategy is
used for the whole page: next to a ruled table, a table without lines is not found.

Line breaks and repeated spaces inside a cell become one space. Rows and columns that are entirely
empty are removed, and every row of a table has the same length.

JSON output is a list of tables. `page` and `index` both start at 1, and `strategy` is the one that
found the table.

```json
[
  {
    "page": 1,
    "index": 1,
    "rows": [["Item", "Qty"], ["Apple", "3"]],
    "strategy": "lines"
  }
]
```

The command exits with status 1 and prints an error if the file cannot be read or needs a password,
if `--pages` is malformed or names a page outside the document, or if output files cannot be written.

### LLM cleanup

`--llm-cleanup` asks the [Claude API](https://platform.claude.com/docs) to repair cells that were
split or shifted into the wrong column. It needs the `llm` extra and an API key:

```bash
uv sync --extra llm
export PDF_TABLES_LLM_API_KEY=...
uv run pdf-tables report.pdf --llm-cleanup
```

**What leaves your machine:** all extracted rows of each table that has at least one empty cell, since
split and shifted cells leave gaps. They are sent to Anthropic, one request per table, which is billed
to your key. The PDF, its file name, text outside those tables and tables without empty cells are not
sent. Without `--llm-cleanup` nothing is sent, even if the key is set.

A response is only used if it is a rectangular list of rows with exactly the same characters as the
original, apart from spaces. Otherwise, or if the request fails or times out, the original rows are
kept and a warning is printed. This check cannot tell whether text was moved to the right cell, so
review the result.

### Python

```python
from pdf_tables import extract_tables

for table in extract_tables("report.pdf", pages="1,3-5"):  # omit pages to read them all
    print(table.page, table.rows)
```

### HTTP API

```bash
uv run uvicorn pdf_tables.api:app --reload
```

| Method | Path | Description | Status |
| --- | --- | --- | --- |
| GET | `/health` | Returns `{"status": "ok"}` | Available |
| POST | `/extract` | Upload a PDF, receive its tables as JSON or CSV | Available |

`POST /extract` takes a multipart form with the PDF as `file`, plus optional `pages` and `strategy`
fields that work like the command line options. The response has the same structure as the JSON
output above.

Add `format=csv` for CSV. One table is returned as a CSV file, several as a zip with one CSV file per
table. File names follow the command line: `report-p1-t1.csv`, or `report.zip` for the zip.

```bash
curl -F file=@report.pdf -F pages=1,3-5 http://127.0.0.1:8000/extract
curl -F file=@report.pdf -F format=csv -OJ http://127.0.0.1:8000/extract  # save under its own name
```

| Status | Meaning |
| --- | --- |
| 200 | The tables. In JSON, the list is empty if none were found |
| 404 | No tables were found, only with `format=csv` |
| 413 | The PDF is larger than `PDF_TABLES_MAX_UPLOAD_MB` |
| 422 | The file cannot be read or needs a password, or a form field is missing or invalid |

Errors are explained in `detail`. The uploaded file is deleted when the request ends.

Interactive docs are served at `http://127.0.0.1:8000/docs`.

### Docker

The image serves the HTTP API as a non-root user. It is not published, so build it first:

```bash
docker build -t pdf-tables .
docker run --rm -p 8000:8000 pdf-tables
```

To change the upload limit, add `-e PDF_TABLES_MAX_UPLOAD_MB=50` to `docker run`. The API has no
authentication, so use `-p 127.0.0.1:8000:8000` if other machines should not reach it.

## Development

```bash
uv sync                      # install dependencies
uv run pytest                # run tests
uv run pytest -s tests/test_accuracy.py  # show the accuracy of each strategy
uv run ruff check            # lint
uv run ruff format           # format
```

To release, set the version with `uv version X.Y.Z`, describe it in [CHANGELOG.md](CHANGELOG.md) and
merge both. Then create the release `vX.Y.Z` on GitHub or push that tag. A workflow runs the checks
and attaches the wheel and sdist, and fails if the tag does not match the version. The package is not
on PyPI.

## Roadmap

| Milestone | Focus |
| --- | --- |
| v0.1 | Extraction core: page selection, text strategy, file output |
| v0.2 | Lattice detection, automatic strategy selection, upload endpoint |
| v0.3 | LLM cleanup, Docker image, documentation, release |

Progress is tracked in the [milestones](https://github.com/Junaidjameel773/pdf-tables/milestones).

## License

[MIT](LICENSE)
