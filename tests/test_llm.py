"""LLM cleanup with a fake client: no test makes a network call."""

import json
import sys
from types import SimpleNamespace

import httpx2
import pytest
from anthropic import APIConnectionError, APITimeoutError
from conftest import ROWS

from pdf_tables import Table, llm
from pdf_tables.cli import main

REQUEST = httpx2.Request("POST", "https://example.com")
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


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param("not json", "Expecting value", id="not-json"),
        pytest.param("[]", "not a rectangular", id="not-an-object"),
        pytest.param('{"rows": []}', "not a rectangular", id="no-rows"),
        pytest.param('{"rows": [["Item", "Qty"], ["Apple"]]}', "not a rectangular", id="uneven"),
        pytest.param('{"rows": [["Item", "Qty"], ["Apple", 3]]}', "not a rectangular", id="number"),
        pytest.param('{"rows": ["ab", "cd"]}', "not a rectangular", id="strings-as-rows"),
        pytest.param('{"rows": [["Item", "Qty"], ["Apple", "4"]]}', "changes the text", id="text"),
        pytest.param(APIConnectionError(request=REQUEST), "Connection error", id="connection"),
        pytest.param(APITimeoutError(request=REQUEST), "timed out", id="timeout"),
    ],
)
def test_failed_cleanup_keeps_the_original_rows(capsys, answer, message):
    table = Table(2, 1, SPLIT, "text")
    assert llm.clean_tables(FakeClient(answer), [table]) == [table]
    warning = capsys.readouterr().err
    assert warning.startswith("warning: page 2, table 1: LLM cleanup failed")
    assert message in warning


def test_cut_off_response_is_rejected(capsys):
    table = Table(1, 1, SPLIT, "text")
    client = FakeClient(json.dumps({"rows": FIXED}), stop_reason="max_tokens")
    assert llm.clean_tables(client, [table]) == [table]
    assert "incomplete response (max_tokens)" in capsys.readouterr().err


def test_request_with_the_real_client(monkeypatch):
    """Run the actual SDK against a fake transport, so that a wrong parameter is noticed."""
    monkeypatch.setenv("PDF_TABLES_LLM_API_KEY", "test-key")
    monkeypatch.setenv("PDF_TABLES_LLM_MODEL", "some-model")
    requests = []

    def respond(request):
        requests.append(request)
        content = [{"type": "text", "text": json.dumps({"rows": FIXED})}]
        body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "some-model"}
        usage = {"input_tokens": 1, "output_tokens": 1}
        return httpx2.Response(
            200, json={**body, "content": content, "stop_reason": "end_turn", "usage": usage}
        )

    http_client = httpx2.Client(transport=httpx2.MockTransport(respond))
    client = llm.create_client().with_options(http_client=http_client)
    assert llm.repair(client, SPLIT) == FIXED
    (request,) = requests
    assert request.headers["authorization"] == "Bearer test-key"
    sent = json.loads(request.content)
    assert sent["model"] == "some-model"
    assert sent["output_config"]["format"]["schema"] == llm.SCHEMA


def test_missing_package(monkeypatch):
    monkeypatch.setenv("PDF_TABLES_LLM_API_KEY", "key")
    monkeypatch.setitem(sys.modules, "anthropic", None)  # makes the import fail
    with pytest.raises(ValueError, match="uv sync --extra llm"):
        llm.create_client()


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
