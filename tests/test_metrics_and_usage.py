from __future__ import annotations

import asyncio
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace

from NaturSQL.ollama_client.async_client import AsyncOllamaClient
from NaturSQL.ollama_client.llm import LLMClient, SQLGenerationResult
from NaturSQL.service import core
from NaturSQL.storage.conversations import (
    ConversationStorage,
    Message,
    summarize_messages_usage,
)
from NaturSQL import ui_gradio


async def test_llm_sql_generation_exposes_optional_ollama_counters(fake_ollama) -> None:
    fake, url = fake_ollama
    fake.responder = lambda body: (
        200,
        {
            "response": "SELECT * FROM details;",
            "model": "test-model",
            "prompt_eval_count": 120,
            "eval_count": 45,
            "total_duration": 1_500_000_000,
            "load_duration": 250_000_000,
        },
    )
    client = LLMClient(AsyncOllamaClient(base_url=url, model="test-model"))

    result = await client.generate_sql_with_metrics("Qui ?", "TABLE details")

    assert result.sql == "SELECT * FROM details;"
    assert result.tokens_available
    assert result.total_tokens == 165
    assert result.llm_duration_ms == 1500
    assert result.load_duration_ms == 250
    assert await client.generate_sql("Qui ?", "TABLE details") == result.sql


async def test_empty_sql_retry_includes_both_ollama_measurements(fake_ollama) -> None:
    fake, url = fake_ollama
    responses = iter(
        [
            {
                "response": " ",
                "model": "test-model",
                "prompt_eval_count": 10,
                "eval_count": 2,
                "total_duration": 100_000_000,
                "load_duration": 10_000_000,
            },
            {
                "response": "SELECT 1",
                "model": "test-model",
                "prompt_eval_count": 20,
                "eval_count": 3,
                "total_duration": 200_000_000,
                "load_duration": 20_000_000,
            },
        ]
    )
    fake.responder = lambda body: (200, next(responses))
    client = LLMClient(AsyncOllamaClient(base_url=url, model="test-model"))

    result = await client.generate_sql_with_metrics("Qui ?", "TABLE details")

    assert result.prompt_tokens == 30
    assert result.completion_tokens == 5
    assert result.llm_duration_ms == 300
    assert result.load_duration_ms == 30


def test_checked_query_aggregates_generation_and_database_metrics(monkeypatch) -> None:
    monkeypatch.setattr(core, "database_schema", lambda question=None: "schema")
    monkeypatch.setattr(core, "value_hints", lambda question: [])
    monkeypatch.setattr(
        core, "execute_query", lambda sql: [{"nom_ens": "Buret"}]
    )

    class FakeLLM:
        def generate_sql_with_metrics(self, question, schema):
            return SQLGenerationResult(
                "SELECT nom_ens FROM details",
                "test",
                200,
                30,
                250_000_000,
                40_000_000,
                250.0,
            )

        def generate_sql_with_values_metrics(self, question, schema, hints):
            return SQLGenerationResult(
                "SELECT nom_ens FROM details WHERE 1 = 1",
                "test",
                100,
                20,
                150_000_000,
                20_000_000,
                150.0,
            )

    result = asyncio.run(core.ask_database_checked("Qui ?", FakeLLM()))

    assert result.status == core.SQL_CHECK_CONCORDANT
    assert result.metrics is not None
    assert result.metrics.prompt_tokens == 300
    assert result.metrics.completion_tokens == 50
    assert result.metrics.total_tokens == 350
    assert result.metrics.tokens_available
    assert result.metrics.llm_duration_ms == 400
    assert result.metrics.sql_duration_ms >= 0


def test_storage_migrates_and_persists_metrics(monkeypatch) -> None:
    now = datetime(2026, 12, 1, 15, 0)
    queries: list[str] = []
    messages: list[dict] = []

    class Cursor:
        lastrowid = 0

        def __init__(self) -> None:
            self.query = ""

        def execute(self, query, params=None):
            self.query = query
            queries.append(query)
            if query.lstrip().startswith("INSERT INTO messages"):
                self.lastrowid += 1
                messages.append(
                    {
                        "id": self.lastrowid,
                        "conversation_id": params[0],
                        "role": params[1],
                        "content": params[2],
                        "sql_generated": params[3],
                        "duration_ms": params[4],
                        "llm_duration_ms": params[5],
                        "sql_duration_ms": params[6],
                        "prompt_tokens": params[7],
                        "completion_tokens": params[8],
                        "total_tokens": params[9],
                        "created_at": now,
                    }
                )

        def fetchall(self):
            if "information_schema.COLUMNS" in self.query:
                return [{"COLUMN_NAME": "id"}, {"COLUMN_NAME": "content"}]
            if self.query.lstrip().startswith("SELECT id, conversation_id"):
                return messages
            return []

        def fetchone(self):
            if "SUM(prompt_tokens)" in self.query:
                assistant_messages = [m for m in messages if m["role"] == "assistant"]
                return {
                    "prompt_tokens": sum(m["prompt_tokens"] or 0 for m in assistant_messages),
                    "completion_tokens": sum(m["completion_tokens"] or 0 for m in assistant_messages),
                    "total_tokens": sum(m["total_tokens"] or 0 for m in assistant_messages),
                    "total_duration_ms": sum(m["duration_ms"] or 0 for m in assistant_messages),
                    "request_count": sum(
                        m["duration_ms"] is not None or m["total_tokens"] is not None
                        for m in assistant_messages
                    ),
                }
            return None

    cursor = Cursor()

    @contextmanager
    def transaction():
        yield cursor

    monkeypatch.setattr("NaturSQL.storage.conversations.db.transaction", transaction)
    storage = ConversationStorage()
    storage.ensure_schema()
    added_columns = [
        query for query in queries if query.startswith("ALTER TABLE messages ADD COLUMN")
    ]
    assert len(added_columns) == 6

    message = storage.add_message(
        7,
        "assistant",
        "Réponse",
        "SELECT 1",
        duration_ms=520,
        llm_duration_ms=500,
        sql_duration_ms=20,
        prompt_tokens=100,
        completion_tokens=25,
    )
    loaded = storage.get_messages(7)
    usage = storage.get_conversation_usage(7)

    assert message.total_tokens == 125
    assert loaded[0].duration_ms == 520
    assert usage.total_tokens == 125
    assert usage.request_count == 1
    assert usage.average_duration_ms == 520


def test_ui_displays_metrics_for_new_and_stored_responses() -> None:
    metrics = core.QueryMetrics(
        total_duration_ms=1420,
        llm_duration_ms=1350,
        sql_duration_ms=12,
        prompt_tokens=320,
        completion_tokens=64,
        total_tokens=384,
        tokens_available=True,
    )
    markdown = ui_gradio._format_bot_response(
        "SELECT 1", [{"result": 1}], metrics=metrics
    )
    assert "**Temps :** 1.42 s &nbsp;|&nbsp; **Tokens :** 384" in markdown

    message = Message(
        id=1,
        conversation_id=7,
        role="assistant",
        content="Réponse",
        sql_generated="SELECT 1",
        created_at=datetime(2026, 12, 1),
        duration_ms=850,
        prompt_tokens=100,
        completion_tokens=20,
        total_tokens=120,
    )
    assert ui_gradio._format_stored_message_metrics_md(message) == (
        "---\n**Temps :** 850 ms &nbsp;|&nbsp; **Tokens :** 120"
    )
    usage = summarize_messages_usage(
        7,
        [
            Message(2, 7, "assistant", "Ancienne réponse", None, datetime(2026, 12, 1)),
            message,
        ],
    )
    assert usage.request_count == 1
    assert "Tokens discussion : <strong>120</strong>" in ui_gradio._format_conversation_usage_html(usage)

    legacy = SimpleNamespace(
        role="assistant",
        content="Réponse\n\n---\n⏱️ **Temps :** 1 s",
        sql_generated="SELECT 1",
        duration_ms=1000,
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
    )
    normalized = ui_gradio._format_history_message_content(legacy)
    assert normalized.endswith("**Temps :** 1.00 s &nbsp;|&nbsp; **Tokens :** 15")
    assert "⏱️" not in normalized
