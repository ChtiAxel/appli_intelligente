"""Tests de non-régression pour les cas limites durcis (F2, F4, F8, F9)."""

from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import os
from unittest.mock import MagicMock, patch

import pymysql
import pytest

from NaturSQL import ui_gradio
from NaturSQL.ollama_client.async_client import AsyncOllamaClient
from NaturSQL.ollama_client.llm import (
    LLMClient,
    _parse_arbitration,
    _parse_verification,
    _strip_markdown_fence,
)
from NaturSQL.ollama_client.ollama_wrapper_iut import OllamaResponseError
from NaturSQL.service import core
from NaturSQL.service.auth import AuthService
from NaturSQL.storage.conversations import ConversationStorage
from NaturSQL.storage.db import enforce_sql_limit, strip_sql_comments
from NaturSQL.storage.users import User, UserAlreadyExistsError, UserStorage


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


# =====================================================================
# F11 - enforce_sql_limit() : UNION avec LIMIT sur la première branche
# =====================================================================


def test_enforce_sql_limit_adds_global_limit_after_union_with_local_limit():
    sql = "SELECT nom_ens FROM details LIMIT 10 UNION SELECT nom_ens FROM enseignants"
    assert (
        enforce_sql_limit(sql, max_rows=50)
        == "SELECT nom_ens FROM details LIMIT 10 UNION SELECT nom_ens FROM enseignants LIMIT 50"
    )


def test_enforce_sql_limit_caps_trailing_union_limit_not_first_branch():
    sql = "SELECT nom_ens FROM details LIMIT 10 UNION ALL SELECT nom_ens FROM enseignants LIMIT 200"
    assert (
        enforce_sql_limit(sql, max_rows=50)
        == "SELECT nom_ens FROM details LIMIT 10 UNION ALL SELECT nom_ens FROM enseignants LIMIT 50"
    )


def test_enforce_sql_limit_keeps_valid_trailing_union_limit():
    sql = "SELECT nom_ens FROM details UNION SELECT nom_ens FROM enseignants LIMIT 20"
    assert enforce_sql_limit(sql, max_rows=50) == sql


# =====================================================================
# F6 - Parsing JSON (arbitrage/vérif) et blocs Markdown avec prose
# =====================================================================


def test_parse_arbitration_handles_extra_braces_and_choice_case():
    arb = _parse_arbitration('Note {1}: {"choix": " a ", "raison": "ok"} (fin {2})')
    assert arb.choice == "A"
    assert arb.reason == "ok"


def test_parse_arbitration_handles_uppercase_ambigu():
    arb = _parse_arbitration('{"choix": "AMBIGU", "question_precision": "TP seuls ?"}')
    assert arb.choice == "ambigu"


def test_parse_verification_handles_extra_braces():
    ver = _parse_verification('Analyse {brut}: {"coherent": true, "probleme": ""}')
    assert ver.coherent is True


def test_strip_markdown_fence_extracts_sql_after_prose():
    raw = "Voici la requête demandée :\n```sql\nSELECT * FROM details\n```"
    assert _strip_markdown_fence(raw) == "SELECT * FROM details"


# =====================================================================
# F7 - AuthService : update_profile doublon + validation role register
# =====================================================================


def test_user_storage_update_profile_translates_integrity_error():
    cursor = MagicMock()
    cursor.execute.side_effect = pymysql.err.IntegrityError(1062, "Duplicate entry")

    @contextmanager
    def fake_tx():
        yield cursor

    with patch("NaturSQL.storage.users.db.transaction", fake_tx):
        with pytest.raises(UserAlreadyExistsError):
            UserStorage().update_profile("Jean", "Dupont", "Alice", "Martin")


def test_auth_service_update_profile_handles_duplicate_gracefully():
    storage = MagicMock()
    storage.update_profile.side_effect = UserAlreadyExistsError("Alice Martin")
    service = AuthService(storage=storage)
    user = User(prenom="Jean", nom="Dupont", mdp="hash")

    res = service.update_profile(user, "Alice", "Martin")

    assert res.ok is False
    assert "existe déjà" in res.message


def test_auth_service_register_rejects_unknown_role():
    storage = MagicMock()
    service = AuthService(storage=storage)

    res = service.register("Secret1!", "Secret1!", "Bob", "Test", role="SUPERADMIN")

    assert res.ok is False
    storage.create_user.assert_not_called()


# =====================================================================
# F10 - strip_sql_comments() : préserve la double négation -- sans espace
# =====================================================================


def test_strip_sql_comments_preserves_double_minus_arithmetic():
    assert strip_sql_comments("SELECT 1--1") == "SELECT 1--1"
    assert "comment" not in strip_sql_comments("SELECT 1 -- comment\nFROM details")


# =====================================================================
# F12 - Helpers UI Gradio (CSV injection, Markdown \n/"None", HTML escape)
# =====================================================================


def test_create_results_csv_neutralizes_formula_injection():
    path = ui_gradio.create_results_csv([{"nom": "=CMD|' /C calc'!A0", "ok": "Dupont"}])
    try:
        with open(path, encoding="utf-8-sig") as handle:
            content = handle.read()
        assert "'=CMD" in content
        assert "Dupont" in content
    finally:
        if path and os.path.exists(path):
            os.remove(path)


def test_format_bot_response_flattens_newlines_and_preserves_string_none():
    md = ui_gradio._format_bot_response("SELECT 1", [{"a": "ligne1\nligne2", "b": "None"}])
    assert "ligne1 ligne2" in md
    assert "| None |" in md


def test_tag_check_notes_escapes_html_payload():
    out = ui_gradio._tag_check_notes("*✔ <script>alert(1)</script>*")
    assert "<script>" not in out
    assert "&lt;script&gt;" in out
