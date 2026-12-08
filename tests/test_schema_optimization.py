from __future__ import annotations

from NaturSQL.service import core


def _sample_columns() -> list[dict[str, str]]:
    return [
        {"TABLE_NAME": "details", "COLUMN_NAME": "nom_ens", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "id_cours", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "annee_scolaire", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "details", "COLUMN_NAME": "type_seance", "DATA_TYPE": "varchar"},
        {"TABLE_NAME": "enseignants", "COLUMN_NAME": "nom_ens", "DATA_TYPE": "varchar"},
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


def _connection_factory(query_count: list[int]):
    class Cursor:
        def __init__(self) -> None:
            self.query = ""

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params=None):
            self.query = query
            query_count[0] += 1

        def fetchall(self):
            if "information_schema.TABLES" in self.query:
                return []
            if "information_schema.COLUMNS" in self.query:
                return _sample_columns()
            return []

    class Connection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return Cursor()

    return Connection


def test_schema_metadata_is_cached_and_can_be_cleared(monkeypatch) -> None:
    core.clear_schema_cache()
    query_count = [0]
    monkeypatch.setattr(
        core, "get_query_connection", lambda **kwargs: _connection_factory(query_count)()
    )

    first = core.database_schema("Qui enseigne le TD1 en R3.02 pour 2026-2027 ?")
    second = core.database_schema("Quelles compétences sont requises ?")

    assert query_count[0] == 3
    assert "TABLE details" in first
    assert "TABLE competences" in second
    core.clear_schema_cache()
    core.database_schema()
    assert query_count[0] == 6


def test_question_routing_uses_whole_words_and_keeps_relevant_tables(monkeypatch) -> None:
    core.clear_schema_cache()
    query_count = [0]
    monkeypatch.setattr(
        core, "get_query_connection", lambda **kwargs: _connection_factory(query_count)()
    )

    standard = core.database_schema(
        "Qui est l'enseignant de R3.02 en 2026-2027 pour le TD1 ?"
    )
    competence = core.database_schema("Quels enseignants ont la compétence Algo ?")
    weekly = core.database_schema(
        "Quels enseignants interviennent la semaine 2024-36 et sur quels cours ?"
    )
    formation = core.database_schema("Quels groupes existent en BUT2 ?")
    no_false_positive = core.database_schema("Quel cours a lieu en début d'année ?")

    assert "'R3.02'" in standard and "'2026-2027'" in standard and "'TD1'" in standard
    assert "TABLE competences" not in standard
    assert "TABLE competences" in competence and "TABLE possede" in competence
    assert "TABLE enseignants" in competence
    assert "TABLE maquette" in weekly and "TABLE semaines" in weekly
    assert "TABLE cours" in weekly and "TABLE details" not in weekly
    assert "TABLE formations" in formation and "TABLE formation_groupe" in formation
    assert "TABLE formations" not in no_false_positive
