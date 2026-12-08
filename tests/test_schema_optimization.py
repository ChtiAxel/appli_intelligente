"""Tests for cached, enriched, and question-filtered database schema."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from NaturSQL.service import core


def _sample_schema_rows() -> list[dict[str, str]]:
    return [
        {"TABLE_NAME": "details", "COLUMN_NAME": "nom_ens", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "prenom_ens", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "id_cours", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "annee_scolaire", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "type_seance", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "enseignants", "COLUMN_NAME": "mail_ens", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "cours", "COLUMN_NAME": "intitule_cours", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "maquette", "COLUMN_NAME": "num_sem", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "semaines", "COLUMN_NAME": "num_sem", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "competences", "COLUMN_NAME": "id_comp", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "possede", "COLUMN_NAME": "competence", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "formations", "COLUMN_NAME": "id_form", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "formation_groupe", "COLUMN_NAME": "type_seance", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "statut", "COLUMN_NAME": "id_status", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "volume_pn", "COLUMN_NAME": "volume", "DATA_TYPE": "double"},
    ]


def test_database_schema_is_cached_and_resettable(monkeypatch) -> None:
    core.clear_schema_cache()
    db_queries = 0

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query: str, params=None) -> None:
            nonlocal db_queries
            db_queries += 1

        def fetchall(self):
            return _sample_schema_rows()

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCursor()

    def _fake_get_conn():
        return _FakeConn()

    monkeypatch.setattr(core, "get_connection", _fake_get_conn)

    s1 = core.database_schema("Qui est l'enseignant de R3.02 en 2026-2027 pour le TD1 ?")
    s2 = core.database_schema("Quelles sont les compétences de Buret ?")
    assert db_queries == 1
    assert "TABLE details (" in s1
    assert "TABLE competences (" not in s1
    assert "TABLE competences (" in s2

    core.clear_schema_cache()
    core.database_schema()
    assert db_queries == 2


def test_database_schema_pruning_and_annotations(monkeypatch) -> None:
    core.clear_schema_cache()

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query: str, params=None) -> None:
            pass

        def fetchall(self):
            return _sample_schema_rows()

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCursor()

    monkeypatch.setattr(core, "get_connection", lambda: _FakeConn())

    # Standard query: only `details` + value hints
    std = core.database_schema("Qui est l'enseignant de R3.02 en 2026-2027 pour le TD1 ?")
    assert "TABLE details (" in std
    assert "Valeurs cles:" in std
    assert "'R3.02'" in std
    assert "'2026-2027'" in std
    assert "'TD1'" in std
    for excluded in ("TABLE statut", "TABLE volume_pn", "TABLE maquette", "TABLE competences"):
        assert excluded not in std

    # Word boundary safety: "début" must not match "but" -> no formations table
    no_false_pos = core.database_schema("Quel cours a lieu en début d'année ?")
    assert "TABLE formations" not in no_false_pos

    # Keyword routing
    comp = core.database_schema("Quels enseignants ont la compétence Algo ?")
    assert "TABLE competences" in comp
    assert "TABLE possede" in comp
    assert "TABLE enseignants" in comp
    assert "TABLE maquette" not in comp

    week = core.database_schema("Quels enseignants interviennent la semaine 2024-36 et sur quels cours ?")
    assert "TABLE maquette" in week
    assert "TABLE semaines" in week
    assert "TABLE enseignants" in week
    assert "nom_ens, prenom_ens" in week
    assert "TABLE cours" in week
    assert "TABLE details" not in week

    form = core.database_schema("Quels groupes existent en BUT2 ?")
    assert "TABLE formations" in form
    assert "TABLE formation_groupe" in form

    # No question: all available tables returned
    full = core.database_schema()
    assert "TABLE statut" in full
    assert "TABLE volume_pn" in full


def test_validate_sql_strips_markdown_fences() -> None:
    assert core.validate_read_only_sql("```sql\nSELECT * FROM details;\n```") == "SELECT * FROM details"
    assert core.validate_read_only_sql("SQL: SELECT 1;") == "SELECT 1"


def test_ask_database_retries_and_repairs_ambiguous_column_error(monkeypatch) -> None:
    core.clear_schema_cache()

    class _FakeCursor:
        def __init__(self) -> None:
            self._last_query = ""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query: str, params=None) -> None:
            self._last_query = query
            if "information_schema.COLUMNS" not in query and "m.type_seance" not in query and "JOIN" in query:
                raise RuntimeError("(1052, \"Column 'type_seance' in where clause is ambiguous\")")

        def fetchall(self):
            if "information_schema.COLUMNS" in self._last_query:
                return _sample_schema_rows()
            return [{"nom_ens": "Buret", "intitule_cours": "Développement efficace"}]

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return _FakeCursor()

    monkeypatch.setattr(core, "get_connection", lambda: _FakeConn())

    class _FakeRetryingLLM:
        def __init__(self) -> None:
            self.correction_calls = 0

        def generate_sql_with_metrics(self, question: str, schema: str):
            return core.SQLGenerationResult(
                sql="SELECT nom_ens FROM maquette JOIN enseignants ON id_ens = id_ens WHERE type_seance = 'CM'",
                prompt_eval_count=100,
                eval_count=20,
                total_duration_ns=500_000_000,
            )

        def correct_sql_with_metrics(self, question: str, schema: str, failed_sql: str, error_message: str):
            self.correction_calls += 1
            assert "ambiguous" in error_message
            return core.SQLGenerationResult(
                sql="SELECT DISTINCT e.nom_ens, c.intitule_cours FROM maquette m JOIN enseignants e ON m.id_ens = e.id_ens JOIN cours c ON m.id_cours = c.id_cours WHERE m.num_sem = '2024-36' AND m.type_seance = 'CM'",
                prompt_eval_count=150,
                eval_count=30,
                total_duration_ns=400_000_000,
            )

    llm = _FakeRetryingLLM()
    res = core.ask_database_with_metrics(
        "Quels enseignants interviennent la semaine 2024-36 et sur quels cours ?",
        llm=llm,
    )
    assert llm.correction_calls == 1
    assert "m.type_seance" in res.sql
    assert res.rows == [{"nom_ens": "Buret", "intitule_cours": "Développement efficace"}]
    assert res.metrics.prompt_tokens == 250
    assert res.metrics.completion_tokens == 50
    assert res.metrics.total_tokens == 300
