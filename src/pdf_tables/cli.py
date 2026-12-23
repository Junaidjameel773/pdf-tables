"""Command line interface."""

import argparse
import csv
import json
import sys
from dataclasses import asdict

from pdfplumber.utils.exceptions import PdfminerException

from pdf_tables.extract import STRATEGIES, extract_tables


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pdf-tables", description="Extract tables from a PDF.")
    parser.add_argument("pdf", help="path to the PDF file")
    parser.add_argument("-f", "--format", choices=["csv", "json"], default="csv")
    parser.add_argument("-p", "--pages", help="pages to read, such as 1,3-5 (default: all)")
    parser.add_argument(
        "-s",
        "--strategy",
        choices=STRATEGIES,
        default="lines",
        help="find tables by ruling lines or by text alignment (default: lines)",
    )
    args = parser.parse_args(argv)

    try:
        tables = extract_tables(args.pdf, args.pages, args.strategy)
    except (OSError, PdfminerException) as exc:
        print(f"error: cannot read {args.pdf}: {exc!r}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.format == "json":
        print(json.dumps([asdict(table) for table in tables], indent=2, ensure_ascii=False))
        return 0

    writer = csv.writer(sys.stdout, lineterminator="\n")
    for position, table in enumerate(tables):
        if position:
            print()  # blank line separates tables
        writer.writerows(table.rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
