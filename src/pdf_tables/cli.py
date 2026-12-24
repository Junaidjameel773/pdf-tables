"""Command line interface."""

import argparse
import csv
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path

from pdfplumber.utils.exceptions import PdfminerException

from pdf_tables import llm
from pdf_tables.extract import STRATEGIES, Table, extract_tables


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pdf-tables", description="Extract tables from a PDF.")
    parser.add_argument("pdf", help="path to the PDF file")
    parser.add_argument("-f", "--format", choices=["csv", "json"], default="csv")
    parser.add_argument("-p", "--pages", help="pages to read, such as 1,3-5 (default: all)")
    parser.add_argument(
        "-s",
        "--strategy",
        choices=STRATEGIES,
        default="auto",
        help="find tables by ruling lines (lines), ruling lines with merged cells (lattice) or "
        "text alignment (text); auto uses the first that works on each page (default: auto)",
    )
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        help="write files here instead of stdout: one CSV per table, or a single JSON file",
    )
    parser.add_argument(
        "--force", action="store_true", help="overwrite existing files in the output directory"
    )
    parser.add_argument(
        "--llm-cleanup",
        action="store_true",
        help="send the rows of tables with empty cells to the Claude API to repair split or "
        "shifted cells; needs PDF_TABLES_LLM_API_KEY",
    )
    args = parser.parse_args(argv)

    try:
        client = llm.create_client() if args.llm_cleanup else None
        tables = extract_tables(args.pdf, args.pages, args.strategy)
        if client:
            tables = llm.clean_tables(client, tables)
    except (OSError, PdfminerException) as exc:
        print(f"error: cannot read {args.pdf}: {exc!r}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    stem = Path(args.pdf).stem
    if args.format == "json":
        text = json.dumps([asdict(table) for table in tables], indent=2, ensure_ascii=False)
        files = {f"{stem}.json": f"{text}\n"}
    else:
        files = csv_files(stem, tables)

    if args.output_dir is None:
        print("\n".join(files.values()), end="")  # blank line separates CSV tables
        return 0

    try:
        write_files(args.output_dir, files, args.force)
    except OSError as exc:
        print(f"error: cannot write to {args.output_dir}: {exc}", file=sys.stderr)
        return 1
    return 0


def csv_files(stem: str, tables: list[Table]) -> dict[str, str]:
    """Map a file name such as report-p1-t2.csv to the CSV text of each table."""
    return {f"{stem}-p{table.page}-t{table.index}.csv": to_csv(table) for table in tables}


def to_csv(table: Table) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(table.rows)
    return buffer.getvalue()


def write_files(directory: Path, files: dict[str, str], force: bool) -> None:
    """Write every file and print its path. Without `force`, write nothing if one exists."""
    directory.mkdir(parents=True, exist_ok=True)
    existing = [name for name in files if (directory / name).exists()]
    if existing and not force:
        raise FileExistsError(f"{', '.join(existing)} already exists, use --force to overwrite")
    for name, text in files.items():
        # newline="" keeps line breaks inside cells intact on every platform
        (directory / name).write_text(text, encoding="utf-8", newline="")
        print(directory / name)


if __name__ == "__main__":
    sys.exit(main())
