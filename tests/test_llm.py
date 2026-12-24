"""LLM cleanup with a fake client: no test makes a network call."""

import json
from types import SimpleNamespace

import pytest
from conftest import ROWS

from pdf_tables import Table, llm
from pdf_tables.cli import main

SPLIT = [["Item", "", "Qty"], ["App", "le", "3"]]
FIXED = [["Item", "Qty"], ["Apple", "3"]]


class FakeClient:
    """Answers every request with the same text, or raises an error."""

    def __init__(self, answer, stop_reason="end_turn"):
        self.answer, self.stop_reason = answer, stop_reason
        self.requests = []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        block = SimpleNamespace(type="text", text=self.answer)
        return SimpleNamespace(stop_reason=self.stop_reason, content=[block])


def test_messy_table_is_repaired():
    client = FakeClient(json.dumps({"rows": FIXED}))
    tables = [Table(1, 1, SPLIT, "text"), Table(1, 2, FIXED, "text")]
    assert llm.clean_tables(client, tables) == [
        Table(1, 1, FIXED, "text"),
        Table(1, 2, FIXED, "text"),
    ]
    (request,) = client.requests  # the second table has no empty cells, so it is not sent
    assert request["messages"] == [{"role": "user", "content": json.dumps(SPLIT)}]


def test_cli_sends_nothing_without_the_flag(monkeypatch, table_pdf):
    monkeypatch.setenv("PDF_TABLES_LLM_API_KEY", "key")
    monkeypatch.setattr(llm, "create_client", lambda: pytest.fail("client created"))
    assert main([str(table_pdf)]) == 0


def test_cli_with_the_flag(monkeypatch, table_pdf, capsys):
    client = FakeClient(json.dumps({"rows": ROWS}))
    monkeypatch.setattr(llm, "create_client", lambda: client)
    assert main([str(table_pdf), "--llm-cleanup", "--pages", "1"]) == 0
    assert capsys.readouterr().out == 'Item,Qty\nApple,3\n"Pear, green",\n'
    assert len(client.requests) == 1


def test_cli_without_a_key(monkeypatch, table_pdf, capsys):
    monkeypatch.delenv("PDF_TABLES_LLM_API_KEY", raising=False)
    assert main([str(table_pdf), "--llm-cleanup"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "error: LLM cleanup needs an API key in PDF_TABLES_LLM_API_KEY\n"
