# Changelog

## 0.3.0 - 2026-12-26

- Optional LLM cleanup of messy tables from the command line, with `--llm-cleanup`
- Docker image for the HTTP API
- [Usage guide](docs/usage.md) with worked examples and troubleshooting
- The wheel and sdist are attached to each GitHub release

## 0.2.0 - 2026-12-24

- `lattice` strategy for ruled tables with merged cells
- `auto` strategy, now the default, which chooses a strategy for each page
- `POST /extract` endpoint with JSON and CSV responses
- Accuracy regression test across strategies

## 0.1.0 - 2026-12-24

- Table extraction to CSV and JSON from the command line
- Page selection with `--pages`
- `text` strategy for tables without ruling lines
- File output with `--output-dir`, one CSV file per table
- Whitespace cleanup, and removal of empty rows and columns
