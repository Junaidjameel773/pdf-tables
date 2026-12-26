"""Replay the console examples in docs/usage.md and compare their output."""

import re
import runpy
import shlex
from pathlib import Path

from fastapi.testclient import TestClient

from pdf_tables.api import app
from pdf_tables.cli import main

DOCS = Path(__file__).parent.parent / "docs"


def run_curl(args):
    """Send the form of a documented curl command to the app, without a server."""
    fields = dict(args[i + 1].split("=", 1) for i, arg in enumerate(args) if arg == "-F")
    path = Path(fields.pop("file").removeprefix("@"))
    files = {"file": (path.name, path.read_bytes())}
    return TestClient(app).post(args[-1], files=files, data=fields).text


def test_console_examples(tmp_path, monkeypatch, capsys):
    guide = (DOCS / "usage.md").read_text(encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    blocks = re.findall(r"```console\n(.*?)```", guide, re.DOTALL)
    examples = [example for block in blocks for example in re.split(r"^\$ ", block, flags=re.M)[1:]]
    assert examples
    for example in examples:
        command, _, expected = example.partition("\n")
        match shlex.split(command):
            case ["uv", "run", "python", "docs/make_sample.py"]:
                runpy.run_path(str(DOCS / "make_sample.py"), run_name="__main__")
            case ["uv", "run", "pdf-tables", *args]:
                main(args)
            case ["curl", *args]:
                print(run_curl(args))
            case _:
                raise AssertionError(f"unexpected command: {command}")
        captured = capsys.readouterr()
        assert (captured.out + captured.err).strip() == expected.strip(), command
