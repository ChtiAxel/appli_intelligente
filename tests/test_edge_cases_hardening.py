"""Tests de non-régression pour les cas limites durcis (F2, F4, F8, F9)."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import patch

import pytest

from NaturSQL.ollama_client.async_client import AsyncOllamaClient
from NaturSQL.ollama_client.llm import LLMClient
from NaturSQL.ollama_client.ollama_wrapper_iut import OllamaResponseError
from NaturSQL.service import core
from NaturSQL.storage.conversations import ConversationStorage


# =====================================================================
# F2 - results_match() : colonnes inversées et zéro négatif
# =====================================================================


def test_results_match_rejects_swapped_same_name_columns():
    rows_a = [{"heures_cm": 10, "heures_td": 20}]
    rows_b = [{"heures_cm": 20, "heures_td": 10}]
    assert not core.results_match(rows_a, rows_b)


def test_results_match_rejects_per_row_column_swap_even_with_different_aliases():
    rows_a = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
    rows_b = [{"x": 1, "y": 2}, {"x": 4, "y": 3}]
    assert not core.results_match(rows_a, rows_b)


def test_results_match_still_allows_consistent_reordered_aliases():
    rows_a = [{"h": Decimal("22.50"), "nom": "Buret"}, {"h": 3, "nom": "Benoit"}]
    rows_b = [{"Nom": "BENOIT", "total": 3.0}, {"Nom": "buret", "total": 22.5}]
    assert core.results_match(rows_a, rows_b)


def test_results_match_treats_negative_zero_rounding_as_zero():
    rows_a = [{"delta": Decimal("-0.00001")}]
    rows_b = [{"delta": 0}]
    assert core.results_match(rows_a, rows_b)


# =====================================================================
# F4 - validate_read_only_sql() : fonctions SQL et alias légitimes
# =====================================================================


@pytest.mark.parametrize(
    "valid_sql",
    [
        "SELECT REPLACE(intitule_cours, 'TP', 'TD') FROM details",
        "SELECT COUNT(*) AS compte FROM details",
        "SELECT COUNT(*) AS utilisateurs FROM details",
    ],
)
def test_validate_read_only_sql_allows_legitimate_replace_function_and_aliases(valid_sql):
    assert core.validate_read_only_sql(valid_sql) == valid_sql


@pytest.mark.parametrize(
    "blocked_sql",
    [
        "REPLACE INTO cours (id_cours) VALUES ('R9.99')",
        "SELECT * FROM compte AS c",
        "SELECT * FROM details JOIN utilisateurs ON 1=1",
        "WITH compte AS (SELECT 1) SELECT * FROM compte",
    ],
)
def test_validate_read_only_sql_still_blocks_dml_replace_and_sensitive_tables(blocked_sql):
    with pytest.raises(ValueError):
        core.validate_read_only_sql(blocked_sql)


# =====================================================================
# F8 - conversations.nom_util : longueur suffisante pour noms longs
# =====================================================================


def test_conversations_schema_allows_long_nom_util():
    executed: list[str] = []

    class FakeCursor:
        def execute(self, sql, params=None):
            executed.append(sql)

        def fetchall(self):
            return []

    @contextmanager
    def fake_tx():
        yield FakeCursor()

    with patch("NaturSQL.storage.conversations.db.transaction", fake_tx):
        ConversationStorage().ensure_schema()

    create_sql = next(q for q in executed if "CREATE TABLE IF NOT EXISTS conversations" in q)
    assert "VARCHAR(255)" in create_sql
    assert "VARCHAR(50)" not in create_sql
    assert any("ALTER TABLE conversations MODIFY COLUMN nom_util VARCHAR(255)" in q for q in executed)


# =====================================================================
# F9 - done_reason == "length" : ne casse pas summarize_results
# =====================================================================


async def test_summarize_results_tolerates_length_truncation(fake_ollama):
    fake, url = fake_ollama
    fake.responder = lambda body: (
        200,
        {"response": "Synthèse partielle des résultats.", "done_reason": "length"},
    )
    llm = LLMClient(AsyncOllamaClient(base_url=url, model="test-model"))

    summary = await llm.summarize_results("Liste des cours ?", [{"id_cours": "R1.01"}])

    assert summary == "Synthèse partielle des résultats."


async def test_generate_sql_still_rejects_length_truncation(fake_ollama):
    fake, url = fake_ollama
    fake.responder = lambda body: (
        200,
        {"response": "SELECT DISTINCT", "done_reason": "length"},
    )
    llm = LLMClient(AsyncOllamaClient(base_url=url, model="test-model"))

    with pytest.raises(OllamaResponseError, match="interrompue"):
        await llm.generate_sql("Quels cours ?", "TABLE details: id_cours varchar")
