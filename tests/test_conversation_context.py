"""Contexte de conversation : une question de suivi tient compte des échanges précédents.

Ollama et MariaDB sont simulés : aucun serveur n'est nécessaire.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest

from NaturSQL import ui_gradio
from NaturSQL.ollama_client.llm import (
    CONTEXT_SYSTEM_PROMPT,
    ConversationTurn,
    LLMClient,
    SQLGenerationResult,
    Verification,
)
from NaturSQL.ollama_client.ollama_wrapper_iut import OllamaConnectionError, OllamaResponseError
from NaturSQL.service import core
from NaturSQL.storage.users import User

USAGE = SQLGenerationResult("", "test", 100, 10, 50_000_000, 5_000_000, 60.0)
TURN = ConversationTurn("Combien d'heures de TP fait Buret ?", "SELECT 1", "Buret fait 22 h de TP.")


def _msg(id_, role, content, sql=None):
    return SimpleNamespace(id=id_, role=role, content=content, sql_generated=sql)


# -- Réécriture par le modèle ------------------------------------------------------------


async def test_rewrite_question_sends_history_and_new_message():
    client = Mock()
    client.generate = AsyncMock(return_value='{"question": "Combien d\'heures de TD fait Buret ?"}')
    rewritten, _ = await LLMClient(client).rewrite_question("et en TD ?", [TURN])
    assert rewritten == "Combien d'heures de TD fait Buret ?"
    payload = json.loads(client.generate.call_args.args[0])
    assert payload["nouveau_message"] == "et en TD ?"
    assert payload["discussion"] == [
        {"question": TURN.question, "sql": TURN.sql, "reponse": TURN.answer}
    ]
    assert client.generate.call_args.kwargs["system"] == CONTEXT_SYSTEM_PROMPT


@pytest.mark.parametrize("response", ["", "pas du JSON", '{"question": ""}', '{"question": 3}', "[]"])
async def test_rewrite_question_rejects_unusable_answer(response):
    client = Mock()
    client.generate = AsyncMock(return_value=response)
    with pytest.raises(OllamaResponseError):
        await LLMClient(client).rewrite_question("et en TD ?", [TURN])


# -- Service -----------------------------------------------------------------------------


async def test_first_question_does_not_call_the_model():
    llm = Mock(rewrite_question=AsyncMock())
    result = await core.contextualize_question("  Qui ?  ", [], llm)
    assert result == core.ContextualizedQuestion("Qui ?")
    llm.rewrite_question.assert_not_called()


async def test_only_recent_turns_are_sent():
    llm = Mock(rewrite_question=AsyncMock(return_value=("Complète ?", USAGE)))
    turns = [ConversationTurn(f"Q{i}") for i in range(core.CONTEXT_MAX_TURNS + 3)]
    result = await core.contextualize_question("et ?", turns, llm)
    assert result == core.ContextualizedQuestion("Complète ?", USAGE)
    assert llm.rewrite_question.call_args.args[1] == turns[-core.CONTEXT_MAX_TURNS:]


async def test_unusable_rewrite_keeps_original_question():
    llm = Mock(rewrite_question=AsyncMock(side_effect=OllamaResponseError("illisible")))
    assert (await core.contextualize_question("et ?", [TURN], llm)).question == "et ?"


async def test_connection_failure_is_propagated():
    llm = Mock(rewrite_question=AsyncMock(side_effect=OllamaConnectionError("hors ligne")))
    with pytest.raises(OllamaConnectionError):
        await core.contextualize_question("et ?", [TURN], llm)


def test_rewrite_cost_is_added_to_metrics():
    metrics = core.QueryMetrics(1000.0, 800.0, 20.0, 300, 50, 350, True, 800.0, None)
    total = core.add_generation_metrics(metrics, USAGE)
    assert (total.prompt_tokens, total.completion_tokens, total.total_tokens) == (400, 60, 460)
    assert total.total_duration_ms == 1060.0
    assert total.llm_duration_ms == 850.0
    assert total.ollama_load_duration_ms == 5.0
    assert core.add_generation_metrics(metrics, None) is metrics
    assert core.add_generation_metrics(None, USAGE) is None


# -- Historique transmis -----------------------------------------------------------------


def test_turns_keep_summary_and_drop_display_elements():
    check = core.CheckedQuery("SELECT 1", [{"nom_ens": "Buret"}], core.SQL_CHECK_CONCORDANT)
    content = ui_gradio._format_bot_response(
        "SELECT 1",
        check.rows,
        summary="Buret donne ce cours.",
        verification=SimpleNamespace(status=core.VERIFICATION_UNAVAILABLE),
        sql_check=check,
        metrics=core.QueryMetrics(),
    )
    (turn,) = ui_gradio._conversation_turns(
        [_msg(1, "user", "Qui ?"), _msg(2, "assistant", content, "SELECT 1")]
    )
    assert turn.question == "Qui ?" and turn.sql == "SELECT 1"
    assert turn.answer.startswith("Buret donne ce cours.")
    assert "| Buret |" in turn.answer
    for noise in ("```", "nsql-check-note", "**Temps :**"):
        assert noise not in turn.answer


def test_turns_keep_clarification_request():
    check = core.CheckedQuery("SELECT 1", [], core.SQL_CHECK_AMBIGUOUS, "", "Quel semestre ?")
    content = ui_gradio._format_bot_response("SELECT 1", [], summary="Rien.", sql_check=check)
    (turn,) = ui_gradio._conversation_turns(
        [_msg(1, "user", "Heures ?"), _msg(2, "assistant", content, "SELECT 1")]
    )
    assert "Quel semestre ?" in turn.answer


def test_turns_ignore_error_messages_and_are_bounded():
    turns = ui_gradio._conversation_turns([
        _msg(1, "user", "Q1"),
        _msg(2, "assistant", ui_gradio._format_error_msg("panne")),
        _msg(3, "user", "Q" * 5000),
        _msg(4, "assistant", "R" * 5000, "S" * 5000),
    ])
    assert turns[0] == ConversationTurn("Q1")
    assert len(turns[1].question + turns[1].sql + turns[1].answer) <= 1200


# -- Interface : la question complète alimente tout le pipeline ---------------------------


@pytest.fixture
def respond():
    with patch("NaturSQL.ui_gradio.AuthService"), patch("NaturSQL.ui_gradio.ConversationStorage") as cls, patch(
        "NaturSQL.ui_gradio.get_system_status", return_value={"mariadb": True, "ollama": True}
    ):
        storage = cls.return_value
        storage.list_conversations.return_value = []
        storage.get_user_activity_stats.return_value = {}
        app = ui_gradio.build_app()
        event = next(f for f in app.fns.values() if f.fn and f.fn.__name__ == "bot_respond")

        async def run(message):
            history = [{"role": "user", "content": message}]
            return [r async for r in event.fn(User("Jean", "Dupont", "hash"), history, 1)]

        yield run, storage


async def test_follow_up_uses_rewritten_question_everywhere(respond):
    run, storage = respond
    storage.get_messages.return_value = [
        _msg(1, "user", TURN.question), _msg(2, "assistant", TURN.answer, TURN.sql)
    ]
    full = "Combien d'heures de TD fait Buret ?"
    with patch("NaturSQL.ui_gradio.ask_database_checked", new_callable=AsyncMock) as ask, patch(
        "NaturSQL.ui_gradio.LLMClient"
    ) as llm, patch.object(LLMClient, "rewrite_question", new_callable=AsyncMock) as rewrite:
        rewrite.return_value = (full, USAGE)
        ask.return_value = core.CheckedQuery("SELECT 2", [{"h": 4}], core.SQL_CHECK_CONCORDANT)
        llm.return_value.summarize_results = AsyncMock(return_value="4 h.")
        llm.return_value.verify_answer = AsyncMock(return_value=Verification(True))
        await run("et en TD ?")
    rewrite.assert_awaited_once_with("et en TD ?", [TURN])
    ask.assert_awaited_once_with(full)
    llm.return_value.summarize_results.assert_awaited_once_with(full, [{"h": 4}])
    # La discussion enregistrée garde les mots de l'utilisateur.
    assert storage.add_message.call_args_list[0].args == (1, "user", "et en TD ?")


async def test_correction_of_a_follow_up_uses_only_earlier_turns(respond):
    run, storage = respond
    follow_up = _msg(3, "user", "et en TD ?")
    answer = _msg(4, "assistant", "4 h.", "SELECT 2")
    storage.get_messages.return_value = [
        _msg(1, "user", TURN.question), _msg(2, "assistant", TURN.answer, TURN.sql), follow_up, answer
    ]
    storage.get_last_exchange.return_value = (follow_up, answer)
    full = "Combien d'heures de TD fait Buret ?"
    with patch("NaturSQL.ui_gradio.ask_database_correction_with_metrics", new_callable=AsyncMock) as ask, patch(
        "NaturSQL.ui_gradio.LLMClient"
    ) as llm, patch.object(LLMClient, "rewrite_question", new_callable=AsyncMock) as rewrite:
        rewrite.return_value = (full, USAGE)
        ask.return_value = core.AskDatabaseResult("SELECT 3", [{"h": 5}], core.QueryMetrics())
        llm.return_value.summarize_results = AsyncMock(return_value="5 h.")
        llm.return_value.verify_answer = AsyncMock(return_value=Verification(True))
        await run("[Correction demandée] : seulement en R5.08")
    rewrite.assert_awaited_once_with("et en TD ?", [TURN])
    ask.assert_awaited_once_with(question=full, previous_sql="SELECT 2", feedback="seulement en R5.08")
