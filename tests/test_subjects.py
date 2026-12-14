"""Référentiel des matières : fichier valide, reconnaissance dans la question, envoi à l'IA."""

from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from NaturSQL.service import core, subjects

APPIA_SQL = Path(__file__).resolve().parents[1] / "src" / "NaturSQL" / "docs" / "bdd" / "appia.sql"


@pytest.fixture(autouse=True)
def fresh_cache():
    subjects._subjects.cache_clear()
    yield
    subjects._subjects.cache_clear()


def _database_courses() -> dict[str, str]:
    dump = APPIA_SQL.read_text(encoding="utf-8")
    block = dump.split("INSERT INTO `cours`", 1)[1].split(";\n", 1)[0]
    return dict(re.findall(r"^\('([^']+)', '((?:[^'\\]|\\.|'')*)'", block, re.MULTILINE))


def test_every_code_exists_in_the_database():
    known = _database_courses()
    assert len(known) > 100
    unknown = {
        code
        for entry in subjects.load_subjects().values()
        for code in entry["cours"]
        if code not in known
    }
    assert not unknown


def test_no_code_or_term_is_duplicated():
    owners: dict[str, str] = {}
    for name, entry in subjects.load_subjects().items():
        assert len(entry["cours"]) == len(set(entry["cours"])), name
        for term in (name, *entry["synonymes"]):
            owner = owners.setdefault(subjects._normalize(term), name)
            assert owner == name, f"« {term} » désigne à la fois {owner} et {name}"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Liste des cours de maths", ["mathématiques"]),
        ("Qui enseigne les MATHEMATIQUES ?", ["mathématiques"]),
        ("Heures en maths et en droit ?", ["mathématiques", "droit"]),
        ("Qui enseigne le réseau ?", ["réseaux"]),
        ("Cours de systèmes d'information", ["gestion"]),  # pas « système »
        ("Qui fait de la qualité de développement ?", ["qualité de développement"]),
        ("Cours de développement web ?", ["web"]),
        ("Qui a la compétence Maths ?", []),  # table competences
        ("Combien d'heures fait Buret en R5.08 ?", []),
        ("", []),
    ],
)
def test_subjects_found_in_question(question, expected):
    assert list(subjects.subjects_in_question(question)) == expected


def test_misleading_titles_are_not_classified_as_maths():
    maths = subjects.load_subjects()["mathématiques"]["cours"]
    assert {"R1.07", "R2.07", "R4.04"} <= set(maths)
    assert not {"R3.03", "R6.B.05"} & set(maths)


def test_block_lists_codes_only_when_a_subject_is_mentioned():
    assert subjects.subjects_block("Combien de salles ?") == ""
    block = subjects.subjects_block("Cours de droit ?")
    assert "- droit : 'R2.11', 'R3.11', 'R6.02'" in block
    assert "anglais" not in block


@pytest.mark.parametrize("content", [": [", "- maths", "maths: [R1.06]", "maths:\n  cours: []", "IUT:\n  cours: [R1.06]\n  definition: x"])
def test_broken_file_never_prevents_an_answer(tmp_path, monkeypatch, content):
    broken = tmp_path / "matieres.yml"
    broken.write_text(content, encoding="utf-8")
    with pytest.raises(Exception):
        subjects.load_subjects(broken)
    monkeypatch.setattr(subjects.load_subjects, "__defaults__", (broken,))
    assert subjects.subjects_block("Cours de maths ?") == ""


@pytest.mark.parametrize(
    "question", ["Qui travaille à l'IUT ?", "Qui a la compétence Docker à l’iut ?"]
)
def test_iut_is_defined_and_never_searched(question):
    block = subjects.subjects_block(question)
    assert subjects.DEFINITIONS_HEADER in block and "- IUT : " in block
    assert subjects.SUBJECTS_HEADER not in block
    assert subjects.subjects_in_question(question) == {}


def test_iut_and_subject_are_combined():
    block = subjects.subjects_block("Qui enseigne le droit à l'IUT ?")
    assert "- IUT : " in block and "- droit : 'R2.11'" in block
    assert "- IUT : " not in subjects.subjects_block("Qui enseigne le droit ?")


def test_subject_adds_a_table_with_course_codes():
    tables = {"details", "cours", "formations", "formation_groupe"}
    assert "details" in core._relevant_schema_tables("Cours de maths en BUT2 ?", tables)
    assert "details" not in core._relevant_schema_tables("Groupes de BUT2 ?", tables)


async def test_codes_are_sent_to_both_sql_generators(monkeypatch):
    monkeypatch.setattr(core, "database_schema", lambda question=None: "TABLE details: id_cours varchar")
    monkeypatch.setattr(core, "learned_rules_block", lambda: "")
    monkeypatch.setattr(core, "value_hints", lambda question: [])
    monkeypatch.setattr(core, "execute_query", lambda sql: [{"n": 1}])
    llm = Mock()
    llm.generate_sql = AsyncMock(return_value="SELECT 1")
    llm.generate_sql_with_values = AsyncMock(return_value="SELECT 1")
    await core.ask_database_checked("Cours de droit ?", llm)
    for call in (llm.generate_sql.call_args, llm.generate_sql_with_values.call_args):
        assert "'R2.11', 'R3.11', 'R6.02'" in call.args[1]
