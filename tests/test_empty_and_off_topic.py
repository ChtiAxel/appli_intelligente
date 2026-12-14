"""Recherche sans résultat et question hors sujet : deux réponses différentes."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock, patch

import pytest

from NaturSQL import ui_gradio
from NaturSQL.ollama_client.llm import OFF_TOPIC_MARKER, Arbitration
from NaturSQL.service import core
from NaturSQL.storage.users import User

SQL = "SELECT nom_ens FROM details WHERE nom_ens = 'Zidane'"


@pytest.mark.parametrize(
    "text",
    [
        OFF_TOPIC_MARKER,
        "hors_sujet.",
        f"SELECT '{OFF_TOPIC_MARKER}'",
        "SELECT * FROM details WHERE 1=0",
        "SELECT * FROM details WHERE FALSE LIMIT 5;",
        "SELECT 'Je ne peux pas écrire de poème.' AS message",
    ],
)
def test_answers_that_read_nothing_are_off_topic(text):
    with pytest.raises(core.OffTopicError):
        core.validated_sql(text)


@pytest.mark.parametrize(
    "sql",
    [
        SQL,
        "SELECT * FROM details WHERE 1=1",
        "SELECT * FROM details WHERE duree_seance = 0",
        "SELECT nom_ens FROM details WHERE commentaire_cours = 'WHERE 1=0'",
        "SELECT nom_ens FROM details WHERE intitule_cours = 'HORS_SUJET'",
    ],
)
def test_real_queries_are_not_off_topic(sql):
    assert core.validated_sql(sql) == sql


def test_forbidden_sql_is_still_refused():
    with pytest.raises(ValueError) as error:
        core.validated_sql("DROP TABLE cours")
    assert not isinstance(error.value, core.OffTopicError)


@pytest.mark.parametrize(
    ("rows", "expected"),
    [([], True), (None, True), ([{"h": None}], True), ([{"n": 0}], False), ([{"a": None, "b": 1}], False)],
)
def test_has_no_data(rows, expected):
    assert core.has_no_data(rows) is expected


async def _ask(monkeypatch, sql_a, sql_b, rows, **llm_methods):
    monkeypatch.setattr(core, "database_schema", lambda question=None: "TABLE details")
    monkeypatch.setattr(core, "learned_rules_block", lambda: "")
    monkeypatch.setattr(core, "value_hints", lambda question: [])
    execute = Mock(side_effect=rows if callable(rows) else lambda sql: rows)
    monkeypatch.setattr(core, "execute_query", execute)
    llm = Mock(
        generate_sql=AsyncMock(return_value=sql_a),
        generate_sql_with_values=AsyncMock(return_value=sql_b),
        **llm_methods,
    )
    return await core.ask_database_checked("Question ?", llm), execute


async def test_both_generators_off_topic_runs_no_query(monkeypatch):
    result, execute = await _ask(monkeypatch, OFF_TOPIC_MARKER, OFF_TOPIC_MARKER, [])
    assert (result.status, result.sql, result.rows) == (core.SQL_CHECK_OFF_TOPIC, "", [])
    assert result.metrics is not None
    execute.assert_not_called()


async def test_one_generator_off_topic_depends_on_the_other_result(monkeypatch):
    result, _ = await _ask(monkeypatch, OFF_TOPIC_MARKER, SQL, [])
    assert result.status == core.SQL_CHECK_OFF_TOPIC
    result, _ = await _ask(monkeypatch, OFF_TOPIC_MARKER, SQL, [{"nom_ens": "Buret"}])
    assert (result.status, result.sql) == (core.SQL_CHECK_SINGLE, SQL)


async def test_empty_result_is_not_off_topic(monkeypatch):
    result, _ = await _ask(monkeypatch, SQL, SQL, [])
    assert (result.status, result.sql) == (core.SQL_CHECK_CONCORDANT, SQL)


async def test_off_topic_answer_after_repair_or_arbitration(monkeypatch):
    repair = AsyncMock(return_value=OFF_TOPIC_MARKER)
    result, _ = await _ask(monkeypatch, "Bonjour !", "Bonjour !", [], repair_sql=repair)
    assert result.status == core.SQL_CHECK_OFF_TOPIC

    other = SQL.replace("Zidane", "Buret")
    arbitrate = AsyncMock(return_value=Arbitration("C", "SELECT 'Je ne sais pas' AS message"))
    result, _ = await _ask(
        monkeypatch, SQL, other, lambda sql: [{"n": 1}] if sql == SQL else [], arbitrate_sql=arbitrate
    )
    assert result.status == core.SQL_CHECK_OFF_TOPIC


async def test_empty_result_uses_fixed_message_without_calling_the_model():
    llm = Mock(summarize_results=AsyncMock())
    for rows in ([], [{"SUM(duree_seance)": None}]):
        answer = await core.summarize_and_verify("Question ?", rows, llm)
        assert (answer.summary, answer.status) == (core.NO_DATA_MESSAGE, None)
    llm.summarize_results.assert_not_called()


def test_displayed_messages_are_different():
    empty = ui_gradio._format_bot_response(SQL, [{"SUM(h)": None}], summary=core.NO_DATA_MESSAGE)
    off_topic = ui_gradio._format_bot_response("", [])
    assert "Aucune donnée trouvée" in empty and "```sql" in empty
    assert "| Sum(H) |" not in empty  # pas de tableau vide
    assert "Je ne peux pas répondre à cette question" in off_topic and "```sql" not in off_topic
    assert "Aucune donnée trouvée" not in off_topic


async def test_off_topic_question_in_the_interface():
    with patch("NaturSQL.ui_gradio.AuthService"), patch("NaturSQL.ui_gradio.ConversationStorage") as cls, patch(
        "NaturSQL.ui_gradio.get_system_status", return_value={"mariadb": True, "ollama": True}
    ):
        storage = cls.return_value
        storage.list_conversations.return_value = []
        storage.get_user_activity_stats.return_value = {}
        app = ui_gradio.build_app()
    event = next(f for f in app.fns.values() if f.fn and f.fn.__name__ == "bot_respond")
    history = [{"role": "user", "content": "bonjour"}]
    with patch("NaturSQL.ui_gradio.ask_database_checked", new_callable=AsyncMock) as ask, patch(
        "NaturSQL.ui_gradio.summarize_and_verify", new_callable=AsyncMock
    ) as summarize:
        ask.return_value = core.CheckedQuery("", [], core.SQL_CHECK_OFF_TOPIC)
        replies = [r async for r in event.fn(User("Jean", "Dupont", "hash"), history, 1)]
    summarize.assert_not_called()
    content = replies[-1][0][-1]["content"]
    assert content.startswith(core.OFF_TOPIC_MESSAGE)
    saved = storage.add_message.call_args_list[-1].args
    assert saved[1] == "assistant" and saved[3] is None
