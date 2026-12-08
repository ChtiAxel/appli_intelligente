"""Unit and integration tests for query timing and token tracking."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from NaturSQL.ollama_client.llm import LLMClient, SQLGenerationResult
from NaturSQL.ollama_client.ollama_wrapper_iut import OllamaGenerateResult
from NaturSQL.service import core
from NaturSQL.storage.conversations import (
    Conversation,
    ConversationStorage,
    ConversationUsage,
    Message,
    summarize_messages_usage,
)
from NaturSQL import ui_gradio


class _FakeWrapper:
    def __init__(self, result: OllamaGenerateResult) -> None:
        self._result = result

    def generate_text(self, **kwargs) -> OllamaGenerateResult:
        return self._result


def test_llm_client_extracts_tokens_and_durations() -> None:
    wrapper = _FakeWrapper(
        OllamaGenerateResult(
            response="  SELECT * FROM details;  ",
            model="qwen2.5-coder",
            done=True,
            total_duration=1_500_000_000,  # 1500 ms
            load_duration=250_000_000,     # 250 ms
            prompt_eval_count=120,
            eval_count=45,
        )
    )
    client = LLMClient(client=wrapper)

    res = client.generate_sql_with_metrics("Qui donne des TP ?", "TABLE details: nom_ens")
    assert isinstance(res, SQLGenerationResult)
    assert res.sql == "SELECT * FROM details;"
    assert res.model == "qwen2.5-coder"
    assert res.tokens_available is True
    assert res.prompt_tokens == 120
    assert res.completion_tokens == 45
    assert res.total_tokens == 165
    assert res.llm_duration_ms == pytest.approx(1500.0)
    assert res.load_duration_ms == pytest.approx(250.0)
    assert client.generate_sql("Qui ?", "SCHEMA") == "SELECT * FROM details;"


def test_llm_client_handles_missing_ollama_counters() -> None:
    wrapper = _FakeWrapper(
        OllamaGenerateResult(
            response="SELECT 1",
            model="test-model",
            done=True,
            total_duration=None,
            load_duration=None,
            prompt_eval_count=None,
            eval_count=None,
        )
    )
    client = LLMClient(client=wrapper)

    res = client.generate_sql_with_metrics("Test ?", "SCHEMA")
    assert res.tokens_available is False
    assert res.prompt_tokens == 0
    assert res.completion_tokens == 0
    assert res.total_tokens == 0
    assert res.llm_duration_ms is None
    assert res.load_duration_ms is None


def test_ask_database_with_metrics_and_backward_compatibility(monkeypatch) -> None:
    class _FakeCursor:
        def __init__(self, mode: str) -> None:
            self.mode = mode

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query: str, params=None) -> None:
            self.last_query = query

        def fetchall(self):
            if "information_schema.COLUMNS" in self.last_query:
                return [
                    {
                        "TABLE_NAME": "details",
                        "COLUMN_NAME": "nom_ens",
                        "DATA_TYPE": "varchar",
                    }
                ]
            return [{"nom_ens": "Buret"}]

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCursor("db")

    monkeypatch.setattr(core, "get_connection", lambda: _FakeConn())

    wrapper = _FakeWrapper(
        OllamaGenerateResult(
            response="SELECT DISTINCT nom_ens FROM details;",
            model="qwen",
            done=True,
            total_duration=800_000_000,
            load_duration=100_000_000,
            prompt_eval_count=200,
            eval_count=30,
        )
    )
    llm = LLMClient(client=wrapper)

    result = core.ask_database_with_metrics("Quels enseignants ?", llm=llm)
    assert result.sql == "SELECT DISTINCT nom_ens FROM details"
    assert result.rows == [{"nom_ens": "Buret"}]
    assert result.metrics.prompt_tokens == 200
    assert result.metrics.completion_tokens == 30
    assert result.metrics.total_tokens == 230
    assert result.metrics.tokens_available is True
    assert result.metrics.llm_duration_ms >= 0.0
    assert result.metrics.sql_duration_ms >= 0.0
    assert result.metrics.total_duration_ms >= result.metrics.llm_duration_ms
    assert result.metrics.ollama_total_duration_ms == pytest.approx(800.0)
    assert result.metrics.ollama_load_duration_ms == pytest.approx(100.0)

    # Backward-compatible 2-tuple helper
    sql, rows = core.ask_database("Quels enseignants ?", llm=llm)
    assert sql == "SELECT DISTINCT nom_ens FROM details"
    assert rows == [{"nom_ens": "Buret"}]

    # Fallback when a test stub only implements generate_sql()
    legacy_stub = SimpleNamespace(generate_sql=lambda q, s: "SELECT nom_ens FROM details")
    stub_result = core.ask_database_with_metrics("Quels enseignants ?", llm=legacy_stub)
    assert stub_result.sql == "SELECT nom_ens FROM details"
    assert stub_result.metrics.tokens_available is False
    assert stub_result.metrics.total_tokens == 0


def test_conversation_storage_persists_and_aggregates_metrics(monkeypatch) -> None:
    executed: list[tuple[str, tuple | None]] = []
    stored_rows: list[dict] = []

    class _FakeCursor:
        def __init__(self) -> None:
            self.lastrowid = 0
            self._last_sql = ""

        def execute(self, sql: str, params=None) -> None:
            self._last_sql = sql
            executed.append((sql, params))
            if sql.lstrip().startswith("INSERT INTO messages"):
                self.lastrowid = len(stored_rows) + 1
                stored_rows.append(
                    {
                        "id": self.lastrowid,
                        "conversation_id": params[0],
                        "role": params[1],
                        "content": params[2],
                        "sql_generated": params[3],
                        "created_at": datetime(2026, 12, 1, 15, 0, 0),
                        "duration_ms": params[4],
                        "llm_duration_ms": params[5],
                        "sql_duration_ms": params[6],
                        "prompt_tokens": params[7],
                        "completion_tokens": params[8],
                        "total_tokens": params[9],
                    }
                )

        def fetchall(self):
            if "information_schema.COLUMNS" in self._last_sql:
                # Simulate legacy table missing all metric columns
                return [{"COLUMN_NAME": "id"}, {"COLUMN_NAME": "content"}]
            if "FROM messages" in self._last_sql:
                return list(stored_rows)
            return []

        def fetchone(self):
            if "SUM(prompt_tokens)" in self._last_sql:
                assistant_rows = [r for r in stored_rows if r["role"] == "assistant"]
                return {
                    "prompt_tokens": sum(r["prompt_tokens"] or 0 for r in assistant_rows),
                    "completion_tokens": sum(r["completion_tokens"] or 0 for r in assistant_rows),
                    "total_tokens": sum(r["total_tokens"] or 0 for r in assistant_rows),
                    "total_duration_ms": sum(r["duration_ms"] or 0.0 for r in assistant_rows),
                    "request_count": sum(
                        1
                        for r in assistant_rows
                        if r["duration_ms"] is not None or r["total_tokens"] is not None
                    ),
                }
            return None

    fake_cursor = _FakeCursor()

    @contextmanager
    def _fake_tx():
        yield fake_cursor

    monkeypatch.setattr("NaturSQL.storage.conversations.db.transaction", _fake_tx)

    storage = ConversationStorage()
    storage.ensure_schema()

    alter_statements = [sql for sql, _ in executed if sql.startswith("ALTER TABLE messages ADD COLUMN")]
    assert len(alter_statements) == 6

    storage.add_message(1, "user", "Question 1")
    msg1 = storage.add_message(
        1,
        "assistant",
        "Réponse 1",
        sql_generated="SELECT 1",
        duration_ms=520.0,
        llm_duration_ms=500.0,
        sql_duration_ms=20.0,
        prompt_tokens=100,
        completion_tokens=25,
    )
    assert msg1.total_tokens == 125

    storage.add_message(1, "user", "Question 2")
    storage.add_message(
        1,
        "assistant",
        "Réponse 2",
        sql_generated="SELECT 2",
        duration_ms=1480.0,
        llm_duration_ms=1450.0,
        sql_duration_ms=30.0,
        prompt_tokens=200,
        completion_tokens=50,
    )

    messages = storage.get_messages(1)
    assert len(messages) == 4
    assert messages[1].total_tokens == 125
    assert messages[3].duration_ms == pytest.approx(1480.0)

    usage = storage.get_conversation_usage(1)
    assert usage.prompt_tokens == 300
    assert usage.completion_tokens == 75
    assert usage.total_tokens == 375
    assert usage.total_duration_ms == pytest.approx(2000.0)
    assert usage.request_count == 2
    assert usage.average_duration_ms == pytest.approx(1000.0)

    in_memory_usage = summarize_messages_usage(1, messages)
    assert in_memory_usage == usage


def test_summarize_messages_usage_ignores_legacy_messages_without_metrics() -> None:
    now = datetime(2026, 12, 1, 15, 0, 0)
    msgs = [
        Message(1, 10, "user", "Hi", None, now),
        Message(2, 10, "assistant", "Old reply", "SELECT 1", now),
        Message(
            3,
            10,
            "assistant",
            "New reply",
            "SELECT 2",
            now,
            duration_ms=650.0,
            prompt_tokens=80,
            completion_tokens=20,
            total_tokens=100,
        ),
    ]
    usage = summarize_messages_usage(10, msgs)
    assert usage == ConversationUsage(
        conversation_id=10,
        prompt_tokens=80,
        completion_tokens=20,
        total_tokens=100,
        total_duration_ms=650.0,
        request_count=1,
    )


def test_ui_formatting_for_request_and_conversation_metrics() -> None:
    metrics = core.QueryMetrics(
        total_duration_ms=1420.0,
        llm_duration_ms=1350.0,
        sql_duration_ms=12.4,
        prompt_tokens=320,
        completion_tokens=64,
        total_tokens=384,
        tokens_available=True,
    )
    md = ui_gradio._format_bot_response(
        "SELECT DISTINCT nom_ens FROM details",
        [{"nom_ens": "Buret"}],
        metrics=metrics,
    )
    assert "**Temps :** 1.42 s &nbsp;|&nbsp; **Tokens :** 384" in md
    for forbidden in ("⏱️", "🔢", "💬", "(", ")"):
        assert forbidden not in md.split("---")[-1]

    no_tok_metrics = core.QueryMetrics(
        total_duration_ms=420.0,
        llm_duration_ms=400.0,
        sql_duration_ms=20.0,
        tokens_available=False,
    )
    md_no_tok = ui_gradio._format_bot_response("SELECT 1", [], metrics=no_tok_metrics)
    assert "**Temps :** 420 ms &nbsp;|&nbsp; **Tokens :** indisponible" in md_no_tok

    stored_msg = Message(
        id=1,
        conversation_id=4,
        role="assistant",
        content="ok",
        sql_generated="SELECT 1",
        created_at=datetime(2026, 12, 2, 13, 0, 0),
        duration_ms=850.0,
        llm_duration_ms=800.0,
        sql_duration_ms=50.0,
        prompt_tokens=100,
        completion_tokens=20,
        total_tokens=120,
    )
    stored_md = ui_gradio._format_stored_message_metrics_md(stored_msg)
    assert stored_md == "---\n**Temps :** 850 ms &nbsp;|&nbsp; **Tokens :** 120"

    legacy_msg = Message(
        id=2,
        conversation_id=4,
        role="assistant",
        content=(
            "```sql\n  1 │ SELECT 1\n```\n\n*Aucun résultat trouvé.*\n\n"
            "---\n⏱️ **Temps :** 24.73 s (LLM : 24.64 s · SQL : 74 ms) &nbsp;|&nbsp; "
            "🔢 **Tokens :** 849 (prompt : 790 + réponse : 59)"
        ),
        sql_generated="SELECT 1",
        created_at=datetime(2026, 12, 2, 13, 0, 0),
        duration_ms=24730.0,
        prompt_tokens=790,
        completion_tokens=59,
        total_tokens=849,
    )
    normalized = ui_gradio._format_history_message_content(legacy_msg)
    assert normalized.endswith("---\n**Temps :** 24.73 s &nbsp;|&nbsp; **Tokens :** 849")
    for forbidden in ("⏱️", "🔢", "💬", "LLM :", "prompt :"):
        assert forbidden not in normalized

    empty_html = ui_gradio._format_conversation_usage_html(None)
    assert "Discussion : <strong>0</strong> requête" in empty_html
    assert "Tokens discussion : <strong>0</strong>" in empty_html
    assert "Temps moyen : <strong>0 ms</strong>" in empty_html

    usage = ConversationUsage(
        conversation_id=4,
        prompt_tokens=1020,
        completion_tokens=220,
        total_tokens=1240,
        total_duration_ms=4260.0,
        request_count=3,
    )
    usage_html = ui_gradio._format_conversation_usage_html(usage)
    assert "Discussion : <strong>3</strong> requêtes" in usage_html
    assert "Tokens discussion : <strong>1 240</strong>" in usage_html
    assert "Temps moyen : <strong>1.42 s</strong>" in usage_html
    for forbidden in ("⏱️", "🔢", "💬", "(", ")"):
        assert forbidden not in usage_html


def test_gradio_app_builds_with_mocked_services(monkeypatch) -> None:
    fake_auth = MagicMock()
    fake_storage = MagicMock()
    fake_storage.list_conversations.return_value = [
        Conversation(1, "rampe.remy", "Test conv", datetime(2026, 12, 1, 15, 0, 0))
    ]
    fake_storage.get_messages.return_value = []
    fake_storage.get_conversation_usage.return_value = ConversationUsage(1)

    monkeypatch.setattr(ui_gradio, "AuthService", lambda: fake_auth)
    monkeypatch.setattr(ui_gradio, "ConversationStorage", lambda: fake_storage)

    demo = ui_gradio.build_app()
    assert demo is not None
    fake_storage.ensure_schema.assert_called_once()
