"""Règles apprises : une correction validée par « J'aime » est retenue pour les questions suivantes."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from NaturSQL.service import core
from NaturSQL.storage import conversations as conversations_module
from NaturSQL.storage.conversations import ConversationStorage
from NaturSQL.ui_gradio import (
    CORRECTION_PREFIX,
    _correction_rule_from_messages,
    _learn_from_liked_correction,
)


def msg(role, content):
    return SimpleNamespace(role=role, content=content)


def corrected_conversation():
    return [
        msg("user", "Donne-moi les profs de l'IUT"),
        msg("assistant", "mauvaise réponse"),
        msg("user", f"{CORRECTION_PREFIX} IUT est le nom du bâtiment, pas une valeur de la base"),
        msg("assistant", "bonne réponse"),
    ]


# -- Quelle règle retenir ? ------------------------------------------------------


def test_like_on_corrected_answer_gives_remark_and_original_question():
    rule = _correction_rule_from_messages(corrected_conversation(), 3)
    assert rule == ("IUT est le nom du bâtiment, pas une valeur de la base", "Donne-moi les profs de l'IUT")


def test_like_on_ordinary_answer_gives_nothing():
    assert _correction_rule_from_messages(corrected_conversation(), 1) is None


@pytest.mark.parametrize("index", [None, -1, 0, 4, 99, "3"])
def test_invalid_or_out_of_range_index_gives_nothing(index):
    assert _correction_rule_from_messages(corrected_conversation(), index) is None


def test_index_given_as_list_is_accepted():
    assert _correction_rule_from_messages(corrected_conversation(), [3]) is not None


def test_empty_remark_gives_nothing():
    messages = corrected_conversation()
    messages[2] = msg("user", CORRECTION_PREFIX + "   ")
    assert _correction_rule_from_messages(messages, 3) is None


def test_original_question_skips_earlier_corrections():
    messages = corrected_conversation() + [
        msg("user", f"{CORRECTION_PREFIX} encore une précision"),
        msg("assistant", "réponse finale"),
    ]
    assert _correction_rule_from_messages(messages, 5) == ("encore une précision", "Donne-moi les profs de l'IUT")


def test_learn_stores_rule_and_reports_whether_it_is_new():
    storage = Mock()
    storage.get_messages.return_value = corrected_conversation()
    storage.add_learned_rule.return_value = True
    assert _learn_from_liked_correction(storage, 7, 3) is True
    storage.add_learned_rule.assert_called_once_with(
        "IUT est le nom du bâtiment, pas une valeur de la base", "Donne-moi les profs de l'IUT"
    )
    storage.add_learned_rule.return_value = False  # déjà connue
    assert _learn_from_liked_correction(storage, 7, 3) is False


def test_learn_does_nothing_for_ordinary_like_and_never_raises():
    storage = Mock()
    storage.get_messages.return_value = corrected_conversation()
    assert _learn_from_liked_correction(storage, 7, 1) is False
    storage.add_learned_rule.assert_not_called()
    storage.get_messages.side_effect = RuntimeError("base indisponible")
    assert _learn_from_liked_correction(storage, 7, 3) is False


# -- Stockage --------------------------------------------------------------------


class FakeCursor:
    def __init__(self, existing=None, rows=None):
        self.existing, self.rows, self.executed = existing, rows or [], []

    def execute(self, sql, params=()):
        self.executed.append((" ".join(sql.split()), params))

    def fetchone(self):
        return self.existing

    def fetchall(self):
        return self.rows


@pytest.fixture
def cursor(monkeypatch):
    holder = {"cursor": FakeCursor()}

    @contextmanager
    def fake_transaction():
        yield holder["cursor"]

    monkeypatch.setattr(conversations_module.db, "transaction", fake_transaction)
    return holder


def test_add_rule_normalizes_text_and_inserts(cursor):
    stored = ConversationStorage().add_learned_rule("  IUT   est\nun bâtiment  ", "  Les profs\nde l'IUT ")
    assert stored is True
    sql, params = cursor["cursor"].executed[-1]
    assert sql.startswith("INSERT INTO learned_rules")
    assert params == ("IUT est un bâtiment", "Les profs de l'IUT")


def test_add_rule_truncates_long_text(cursor):
    ConversationStorage().add_learned_rule("x" * 1000, "q" * 1000)
    _, (rule, question) = cursor["cursor"].executed[-1]
    assert len(rule) == ConversationStorage.RULE_MAX_CHARS
    assert len(question) == ConversationStorage.QUESTION_MAX_CHARS


def test_add_rule_ignores_empty_and_duplicate(cursor):
    assert ConversationStorage().add_learned_rule("   ") is False
    assert cursor["cursor"].executed == []  # rien n'est écrit
    cursor["cursor"] = FakeCursor(existing={"id": 1})
    assert ConversationStorage().add_learned_rule("déjà là") is False
    assert not any(sql.startswith("INSERT") for sql, _ in cursor["cursor"].executed)


def test_rule_is_not_linked_to_a_user_or_conversation(cursor):
    ConversationStorage().add_learned_rule("règle", "question")
    sql, _ = cursor["cursor"].executed[-1]
    assert "nom_util" not in sql and "conversation_id" not in sql


def test_list_rules_returns_pairs_newest_first(cursor):
    cursor["cursor"] = FakeCursor(rows=[
        {"rule_text": "récente", "source_question": "q2"},
        {"rule_text": "ancienne", "source_question": None},
    ])
    assert ConversationStorage().list_learned_rules(5) == [("récente", "q2"), ("ancienne", None)]
    sql, params = cursor["cursor"].executed[-1]
    assert "ORDER BY id DESC" in sql and params == (5,)


# -- Utilisation dans les consignes de l'IA --------------------------------------


def test_rules_block_is_empty_without_rules_or_when_reading_fails(monkeypatch):
    assert core.learned_rules_block() == ""  # fixture : aucune règle
    monkeypatch.setattr(core, "fetch_learned_rules", Mock(side_effect=RuntimeError("base indisponible")))
    assert core.learned_rules_block() == ""


def test_rules_block_lists_rules_with_their_question(monkeypatch):
    monkeypatch.setattr(core, "fetch_learned_rules", lambda: [("IUT est un bâtiment", "profs de l'IUT"), ("Règle seule", None)])
    block = core.learned_rules_block()
    assert core.LEARNED_RULES_HEADER in block
    assert "- À propos de « profs de l'IUT » : IUT est un bâtiment" in block
    assert "- Règle seule" in block
    assert "lecture seule" in block  # les règles ne remplacent pas la lecture seule


async def test_rules_are_sent_to_the_sql_generator(monkeypatch):
    monkeypatch.setattr(core, "database_schema", lambda question=None: "TABLE details (nom_ens)")
    monkeypatch.setattr(core, "fetch_learned_rules", lambda: [("IUT est un bâtiment", "profs de l'IUT")])
    llm = Mock()
    llm.generate_sql = AsyncMock(return_value="SELECT nom_ens FROM details")

    await core.text_to_sql("Donne-moi les profs de l'IUT", llm)

    schema_sent = llm.generate_sql.call_args.args[1]
    assert schema_sent.startswith("TABLE details (nom_ens)")
    assert "IUT est un bâtiment" in schema_sent


def test_rules_table_cannot_be_queried_by_the_model():
    with pytest.raises(ValueError):
        core.validate_read_only_sql("SELECT rule_text FROM learned_rules")
