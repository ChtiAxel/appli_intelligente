"""Tests des petites fonctions de la page Profil (initiales, activité récente)."""

from __future__ import annotations

from datetime import datetime
from types import SimpleNamespace

from NaturSQL.ui_gradio import (
    _AVATAR_COLORS,
    _avatar_color,
    _profile_initials,
    _profile_recent_html,
)


def conv(cid, title, created=None):
    return SimpleNamespace(id=cid, title=title, created_at=created or datetime.now())


def test_initials_take_first_letter_of_first_and_last_name():
    assert _profile_initials("Raphaël", "Deroo") == "RD"
    assert _profile_initials("  élise", "-martin") == "ÉM"
    assert _profile_initials("", "") == "?"


def test_avatar_color_is_stable_and_from_palette():
    assert _avatar_color("rderoo") == _avatar_color("rderoo")
    assert _avatar_color("rderoo") in _AVATAR_COLORS
    assert _avatar_color("") in _AVATAR_COLORS


def test_recent_html_empty_message():
    assert "Aucune discussion" in _profile_recent_html([])


def test_recent_html_escapes_titles_and_limits_to_five():
    convs = [conv(i, f"Question {i}") for i in range(1, 8)]
    convs[0].title = '<script>alert("x")</script>'
    out = _profile_recent_html(convs)
    assert out.count('class="profile-recent-item"') == 5
    assert 'data-cid="1"' in out and 'data-cid="6"' not in out
    assert "<script>" not in out
    assert "&lt;script&gt;" in out


def test_recent_html_shows_year_only_when_different():
    this_year = datetime.now().year
    out = _profile_recent_html([conv(1, "a", datetime(this_year, 11, 25)), conv(2, "b", datetime(2020, 3, 2))])
    assert "25 nov." in out and f"25 nov. {this_year}" not in out
    assert "2020" in out



def test_typing_indicator_has_label_bar_and_timer():
    from NaturSQL.ui_gradio import TYPING_HTML, _is_typing, custom_css, force_light_mode_js

    assert _is_typing({"role": "assistant", "content": TYPING_HTML})
    for part in ("typing-label", "typing-bar", "typing-timer"):
        assert part in TYPING_HTML
        assert f".{part}" in custom_css
    assert "<span></span>" not in TYPING_HTML  # plus de trois points
    assert "typing-timer" in force_light_mode_js


def test_typing_html_shows_stage_with_empty_timer_and_escapes_label():
    from NaturSQL.ui_gradio import _is_typing, _typing_html

    rendered = _typing_html("Étape <b>x</b>")
    assert "&lt;b&gt;" in rendered and "<b>" not in rendered
    assert '<span class="typing-timer"></span>' in rendered  # rempli par le script de la page
    assert _is_typing({"role": "assistant", "content": rendered})


async def test_run_with_stages_relays_each_stage_then_returns_result():
    import asyncio

    from NaturSQL.service import core
    from NaturSQL.ui_gradio import _run_with_stages

    async def pipeline():
        core._report_stage("un")
        await asyncio.sleep(0.01)
        core._report_stage("deux")
        await asyncio.sleep(0.01)
        return "fini"

    box, shown = [], []
    async for update in _run_with_stages(pipeline(), box, lambda label: label):
        shown.append(update)
    assert shown == ["un", "deux"]
    assert box == ["fini"]
    assert core.stage_reporter.get() is None  # rien ne fuit hors de la tâche


async def test_run_with_stages_propagates_pipeline_errors():
    import pytest

    from NaturSQL.ui_gradio import _run_with_stages

    async def failing():
        raise ValueError("boom")

    with pytest.raises(ValueError, match="boom"):
        async for _ in _run_with_stages(failing(), [], lambda label: label):
            pass


async def test_summarize_and_verify_reports_answer_then_verification_stages():
    from unittest.mock import AsyncMock, Mock

    from NaturSQL.service import core

    llm = Mock()
    llm.summarize_results = AsyncMock(return_value="Synthèse.")
    llm.verify_answer = AsyncMock(return_value=Mock(coherent=True))
    seen = []
    token = core.stage_reporter.set(seen.append)
    try:
        await core.summarize_and_verify("q", [{"a": 1}], llm)
        await core.summarize_and_verify("q", [], llm)  # aucun résultat : pas de vérification
    finally:
        core.stage_reporter.reset(token)
    assert seen == [core.STAGE_ANSWER, core.STAGE_VERIFY, core.STAGE_ANSWER]
