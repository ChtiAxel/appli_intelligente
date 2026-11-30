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

