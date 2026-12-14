"""Gradio application entry point."""

from __future__ import annotations
import asyncio
import itertools
import os
import base64
import html
import json
import re
import csv
import tempfile
from datetime import datetime
import gradio as gr
from datetime import datetime, date
from typing import Optional, Any
from .service.auth import AuthService, get_role_label, UserRole, ROLE_LABELS
from .storage.conversations import ConversationStorage
from .storage.users import User
from .service.core import (
    NO_DATA_MESSAGE,
    OFF_TOPIC_MESSAGE,
    SQL_CHECK_AMBIGUOUS,
    SQL_CHECK_ARBITRATED,
    SQL_CHECK_CONCORDANT,
    SQL_CHECK_CORRECTED,
    SQL_CHECK_OFF_TOPIC,
    SQL_CHECK_SINGLE,
    SQL_CHECK_UNRESOLVED,
    VERIFICATION_CORRECTED,
    VERIFICATION_FAILED,
    VERIFICATION_OK,
    VERIFICATION_UNAVAILABLE,
    OffTopicError,
    add_generation_metrics,
    ask_database_checked,
    ask_database_correction_with_metrics,
    contextualize_question,
    has_no_data,
    stage_reporter,
    summarize_and_verify,
)
from .service.monitoring import get_system_status
from .ollama_client.llm import ConversationTurn, LLMClient
from .ollama_client.ollama_wrapper_iut import OllamaConnectionError
from shared.logging import configure_logging, get_logger

logger = get_logger("ui_gradio")

def load_markdown(filename: str) -> str:
    candidates = [
        os.path.join(os.path.dirname(__file__), "..", "..", "docs", "legal", filename),
        os.path.join(os.path.dirname(__file__), "docs", "legal", filename),
        os.path.join(os.path.dirname(__file__), "docs", filename),
        os.path.join(os.path.dirname(__file__), "..", "..", filename),
    ]
    for path in candidates:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    return f"Fichier {filename} introuvable."

# Load logo as base64 for embedding in HTML
logo_path = os.path.join(os.path.dirname(__file__), "..", "..", "docs", "assets", "logo.png")
try:
    with open(logo_path, "rb") as f:
        b64_logo = base64.b64encode(f.read()).decode("utf-8")
    logo_html = f'<a href="#" style="text-decoration: none;" onclick="document.getElementById(\'btn-go-home\').click(); return false;"><div style="display: flex; align-items: center; gap: 10px;"><img src="data:image/png;base64,{b64_logo}" style="height: 32px;" /> <h2 style="margin:0; font-weight:600; color:black;">NaturSQL</h2></div></a>'
except Exception:
    b64_logo = ""
    logo_html = '<a href="#" style="text-decoration: none;" onclick="document.getElementById(\'btn-go-home\').click(); return false;"><h2 style="margin:0; font-weight:600; color:black;">NaturSQL</h2></a>'

# Script to remove dark mode forcefully from Gradio
force_light_mode_js = """
function() {
    document.body.classList.remove('dark');

    // --- Bouton « œil » : afficher / masquer le mot de passe (tous les champs mot de passe) ---
    // Par défaut l'œil est barré (mot de passe masqué) ; un clic affiche le texte.
    if (!window.__nsqlEyeButtons) {
        window.__nsqlEyeButtons = true;
        const svg = (inner) =>
            '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" ' +
            'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + inner + '</svg>';
        const EYE_CROSSED = svg(
            '<path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/>' +
            '<path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/>' +
            '<path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/>');
        const EYE_OPEN = svg('<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/>');
        const paintEye = (button, visible) => {
            button.innerHTML = visible ? EYE_OPEN : EYE_CROSSED;
            const label = visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe';
            button.setAttribute('aria-label', label);
            button.setAttribute('title', label);
            button.setAttribute('aria-pressed', visible ? 'true' : 'false');
        };
        const addEyeButtons = () => {
            document.querySelectorAll('input[type="password"]:not([data-nsql-eye])').forEach((input) => {
                const host = input.parentElement;
                if (!host) return;
                input.setAttribute('data-nsql-eye', '1');
                host.querySelectorAll(':scope > .nsql-eye-btn').forEach((old) => old.remove());
                host.classList.add('nsql-eye-host');
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'nsql-eye-btn';
                paintEye(button, false);
                // Garde le curseur dans le champ quand on clique sur l'œil.
                button.addEventListener('mousedown', (e) => e.preventDefault());
                button.addEventListener('click', () => {
                    const show = input.type === 'password';
                    input.type = show ? 'text' : 'password';
                    paintEye(button, show);
                });
                input.insertAdjacentElement('afterend', button);
            });
        };
        let eyeScheduled = false;
        new MutationObserver(() => {
            if (eyeScheduled) return;
            eyeScheduled = true;
            requestAnimationFrame(() => { eyeScheduled = false; addEyeButtons(); });
        }).observe(document.body, {childList: true, subtree: true});
        addEyeButtons();
    }

    // --- Indicateur de réponse en cours : temps écoulé depuis l'apparition du message ---
    // Le chrono compte depuis l'apparition de l'indicateur et continue quand l'étape (donc le
    // texte) est remplacée par le serveur ; il repart de zéro seulement quand l'indicateur disparaît.
    if (!window.__nsqlTypingTimer) {
        window.__nsqlTypingTimer = true;
        let waitStart = null;
        const tickTimer = () => {
            const timers = document.querySelectorAll('.typing-timer');
            if (!timers.length) { waitStart = null; return; }
            if (waitStart === null) waitStart = Date.now();
            const s = Math.floor((Date.now() - waitStart) / 1000);
            const text = s < 60 ? s + ' s' : Math.floor(s / 60) + ' min ' + String(s % 60).padStart(2, '0') + ' s';
            timers.forEach((el) => { if (el.textContent !== text) el.textContent = text; });
        };
        setInterval(tickTimer, 250);
        // Mise à jour immédiate quand le serveur remplace le message (changement d'étape).
        let tickScheduled = false;
        new MutationObserver(() => {
            if (tickScheduled) return;
            tickScheduled = true;
            requestAnimationFrame(() => { tickScheduled = false; tickTimer(); });
        }).observe(document.body, {childList: true, subtree: true, characterData: true});
    }

    // --- Historique des conversations : clic, menu « ⋯ », renommage, suppression ---
    // Les actions sont transmises au serveur via un champ texte et un bouton cachés.
    const sendConvAction = (payload) => {
        const field = document.querySelector('#conv-action-input textarea, #conv-action-input input');
        const trigger = document.getElementById('conv-action-btn');
        if (!field || !trigger) return;
        field.value = JSON.stringify({...payload, nonce: Date.now()});
        field.dispatchEvent(new Event('input', {bubbles: true}));
        setTimeout(() => trigger.click(), 0);
    };
    const closeMenus = (except) => {
        document.querySelectorAll('.conv-item.menu-open').forEach((item) => {
            if (item !== except) item.classList.remove('menu-open');
        });
    };
    const positionMenu = (item, btn) => {
        const menu = item.querySelector('.conv-menu');
        if (!menu || !btn) return;
        const btnRect = btn.getBoundingClientRect();
        const menuWidth = menu.offsetWidth || 140;
        const menuHeight = menu.offsetHeight || 76;
        const left = Math.min(
            window.innerWidth - menuWidth - 8,
            Math.max(8, btnRect.right - menuWidth)
        );
        const list = item.closest('.conv-list');
        const maxBottom = list
            ? Math.min(window.innerHeight - 8, list.getBoundingClientRect().bottom - 4)
            : window.innerHeight - 8;
        const fitsBelow = btnRect.bottom + 2 + menuHeight <= maxBottom;
        const top = fitsBelow
            ? btnRect.bottom + 2
            : Math.max(8, btnRect.top - menuHeight - 2);
        menu.style.left = left + 'px';
        menu.style.top = top + 'px';
    };
    const startRename = (item) => {
        const titleEl = item.querySelector('.conv-title');
        if (!titleEl || item.querySelector('.conv-rename-input')) return;
        const input = document.createElement('input');
        input.className = 'conv-rename-input';
        input.value = item.dataset.title || titleEl.textContent;
        input.maxLength = 255;
        titleEl.replaceWith(input);
        input.focus();
        input.select();
        let done = false;
        const finish = (commit) => {
            if (done) return;
            done = true;
            const value = input.value.trim();
            input.replaceWith(titleEl);
            if (commit && value && value !== item.dataset.title) {
                titleEl.textContent = value;
                sendConvAction({action: 'rename', cid: Number(item.dataset.cid), title: value});
            }
        };
        input.addEventListener('keydown', (e) => {
            e.stopPropagation();
            if (e.key === 'Enter') { e.preventDefault(); finish(true); }
            if (e.key === 'Escape') { e.preventDefault(); finish(false); }
        });
        input.addEventListener('blur', () => finish(true));
        input.addEventListener('click', (e) => e.stopPropagation());
    };
    if (!window.__natursqlConvHandlers) {
        window.__natursqlConvHandlers = true;
        document.addEventListener('click', (e) => {
            const recent = e.target.closest('.profile-recent-item');
            if (recent) {
                sendConvAction({action: 'select', cid: Number(recent.dataset.cid), open: true});
                return;
            }
            const item = e.target.closest('.conv-item');
            if (!item) { closeMenus(null); return; }
            const actionBtn = e.target.closest('[data-conv-action]');
            const menuBtn = e.target.closest('.conv-menu-btn');
            if (menuBtn) {
                e.stopPropagation();
                const open = !item.classList.contains('menu-open');
                closeMenus(item);
                item.classList.toggle('menu-open', open);
                if (open) positionMenu(item, menuBtn);
                return;
            }
            if (actionBtn) {
                e.stopPropagation();
                closeMenus(null);
                if (actionBtn.dataset.convAction === 'rename') {
                    startRename(item);
                } else if (actionBtn.dataset.convAction === 'delete') {
                    const title = item.dataset.title || '';
                    if (window.confirm('Supprimer la discussion « ' + title + ' » ? Cette action est irréversible.')) {
                        sendConvAction({action: 'delete', cid: Number(item.dataset.cid)});
                    }
                }
                return;
            }
            if (e.target.closest('.conv-rename-input')) return;
            closeMenus(null);
            document.querySelectorAll('.conv-item.active').forEach((el) => el.classList.remove('active'));
            item.classList.add('active');
            sendConvAction({action: 'select', cid: Number(item.dataset.cid)});
        });
        document.addEventListener('keydown', (e) => {
            const item = e.target.classList && e.target.classList.contains('conv-item') ? e.target : null;
            if (item && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); item.click(); }
            if (e.key === 'Escape') closeMenus(null);
        });
        document.addEventListener('scroll', () => closeMenus(null), true);
        window.addEventListener('resize', () => closeMenus(null));
    }
}
"""

# Bouton « Conversations » : ouvre/ferme le panneau d'historique (sans aller-retour serveur).
toggle_sidebar_js = """
() => {
    const page = document.getElementById('conv-page');
    const pageVisible = page && page.offsetParent !== null;
    if (pageVisible) {
        document.body.classList.toggle('nsql-sidebar-hidden');
    } else {
        document.body.classList.remove('nsql-sidebar-hidden');
    }
}
"""

# Bascule Avec SQL / Sans SQL : purement visuelle, pour ne jamais interrompre une réponse en cours.
toggle_sql_js = """
(mode) => {
    document.body.classList.toggle('nsql-hide-sql', mode === 'Sans SQL');
}
"""

custom_css = """
html, body {
    margin: 0 !important;
    padding: 0 !important;
    background-color: #f8f9fa !important;
    min-height: 100vh;
}
.gradio-container {
    padding: 0 !important;
    margin: 0 !important;
    max-width: 100% !important;
}
.gradio-container > .main, .gradio-container > .main > .wrap {
    padding: 0 !important;
    margin: 0 !important;
    max-width: 100% !important;
}
.header {
    position: relative;
    background: white;
    padding-top: 12px !important;
    padding-bottom: 12px !important;
    padding-left: 2rem;
    padding-right: 2rem;
    border-bottom: 1px solid #e5e7eb;
    width: 100vw;
    margin-left: calc(-50vw + 50%) !important;
    margin-top: 0 !important;
    box-sizing: border-box;
    margin-bottom: 0 !important;
    gap: 0 !important;
}
/* Supprime l'espacement Gradio (16 px) entre l'en-tête et le contenu */
.header + .main-content {
    margin-top: calc(-1 * var(--layout-gap, 16px)) !important;
}
.header > .row, .header .header-bar {
    align-items: center !important;
    min-height: 48px;
}
.header-bar .html-container {
    padding: 0 !important;
}
.header-bar .prose h2 {
    line-height: 1.2 !important;
}
.header-bar .prose > a {
    display: inline-flex !important;
    align-items: center !important;
    padding: 0 !important;
}
.main-content {
    min-height: calc(100vh - 320px); 
}
.auth-card {
    background: white;
    padding: 2.5rem;
    border-radius: 0.5rem;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.05);
    margin: 3rem auto 0 auto;
    max-width: 450px;
}
.profile-card {
    background: #ffffff !important;
    padding: 2rem 2.25rem !important;
    border-radius: 12px !important;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.05) !important;
    margin: 2rem auto !important;
    max-width: 480px !important;
    border: 1px solid #e5e7eb !important;
}
/* ===================== Page profil : deux colonnes ===================== */
#profile-page {
    width: 100%;
    max-width: 760px;
    margin: 1.5rem auto 2.5rem auto !important;
    padding: 0 1rem !important;
    box-sizing: border-box;
    gap: 16px !important;
}
.profile-topbar {
    justify-content: space-between !important;
    align-items: center !important;
    gap: 10px !important;
}
.profile-topbar button {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
}
/* Zone de message du profil : n'occupe aucune place tant qu'elle est vide */
.profile-status:not(:has(.status-msg)) {
    display: none !important;
}
.profile-main {
    gap: 16px !important;
}
.profile-panel {
    background: #ffffff !important;
    border: 1px solid #e5e7eb !important;
    border-radius: 12px !important;
    padding: 20px 22px !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04) !important;
    gap: 10px !important;
}
/* En-tête du profil : pas de carte, juste l'identité et les chiffres */
.profile-hero,
.profile-hero > .html-container {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
}
/* Champs du formulaire : pas de groupe gris bordé à l'intérieur de la carte */
.profile-panel .form {
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
    gap: 12px !important;
}
.profile-panel .form > .block,
.profile-panel .html-container,
.danger-zone .html-container {
    padding: 0 !important;
}
.profile-section-title {
    font-size: 16px;
    font-weight: 700;
    color: #111827;
    margin: 0 0 2px 0;
}
.profile-section-desc {
    font-size: 13px;
    color: #6b7280;
    margin: 0;
    line-height: 1.45;
}
.profile-actions-row {
    justify-content: flex-end !important;
    gap: 10px !important;
    flex-wrap: wrap !important;
}
.profile-actions-row button {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
    padding: 0 18px !important;
}
.profile-header {
    display: flex;
    flex-direction: column;
    gap: 16px;
    width: 100%;
    padding: 4px 2px 8px 2px;
}
.profile-ident {
    display: flex;
    align-items: center;
    gap: 16px;
}
.profile-initials {
    flex: 0 0 auto;
    width: 64px;
    height: 64px;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #ffffff;
    font-size: 24px;
    font-weight: 700;
    letter-spacing: 0.02em;
    user-select: none;
}
.profile-name {
    font-size: 24px;
    font-weight: 700;
    color: #111827;
    margin: 0 0 6px 0;
    line-height: 1.2;
    word-break: break-word;
}
.profile-id {
    font-size: 13px;
    color: #6b7280;
    word-break: break-all;
}
.profile-role {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 10px;
    font-size: 13px;
    color: #6b7280;
}
.profile-stats-grid {
    display: grid !important;
    grid-template-columns: repeat(3, 1fr) !important;
    border-top: 1px solid #e5e7eb !important;
    border-bottom: 1px solid #e5e7eb !important;
    padding: 12px 0 !important;
    width: 100% !important;
}
.profile-stat-box {
    display: flex !important;
    flex-direction: column !important;
    align-items: flex-start !important;
    padding: 0 12px !important;
}
.profile-stat-box + .profile-stat-box {
    border-left: 1px solid #e5e7eb !important;
}
.profile-stat-value {
    font-size: 18px !important;
    font-weight: 700 !important;
    color: #111827 !important;
    line-height: 1.2 !important;
}
.profile-stat-label {
    font-size: 12px !important;
    color: #6b7280 !important;
    margin-top: 2px !important;
}
@media (max-width: 560px) {
    .profile-stats-grid { grid-template-columns: 1fr !important; gap: 10px !important; }
    .profile-stat-box + .profile-stat-box { border-left: none !important; }
}
/* Activité récente */
.profile-recent-list {
    display: flex;
    flex-direction: column;
    gap: 6px;
}
.profile-recent-list .profile-recent-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    width: 100%;
    margin: 0 !important;
    padding: 10px 12px !important;
    border: 1px solid #eef0f3;
    border-radius: 8px;
    background: #ffffff;
    color: #111827;
    font-size: 14px;
    text-align: left;
    cursor: pointer;
}
.profile-recent-list .profile-recent-item:hover,
.profile-recent-list .profile-recent-item:focus-visible { background: #f3f4f6; }
.profile-recent-title {
    flex: 1 1 auto;
    min-width: 0;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.profile-recent-date {
    flex: 0 0 auto;
    margin-left: 12px;
    color: #6b7280;
    font-size: 12px;
}
.profile-recent-empty {
    font-size: 13px;
    color: #9ca3af;
}
/* Sécurité, données, zone de danger */
.profile-accordion {
    border: 1px solid #e5e7eb !important;
    border-radius: 8px !important;
    background: #fafafa !important;
    padding: 0.5rem 0.75rem !important;
}
.danger-zone {
    padding: 18px 22px !important;
    border: 1px solid #fecaca !important;
    background-color: #fef2f2 !important;
    border-radius: 12px !important;
    gap: 8px !important;
}
.danger-zone-title {
    font-size: 15px !important;
    font-weight: 700 !important;
    color: #991b1b !important;
    margin-bottom: 4px !important;
}
.danger-zone-desc {
    font-size: 13px !important;
    color: #7f1d1d !important;
    line-height: 1.45 !important;
}
.danger-zone button {
    align-self: flex-start !important;
    width: auto !important;
}
.delete-confirm-box {
    padding: 0.85rem !important;
    background: #ffffff !important;
    border: 1px solid #fca5a5 !important;
    border-radius: 8px !important;
}
.doc-card {
    background: white;
    padding: 2.5rem;
    border-radius: 0.5rem;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.05);
    margin: 0 auto;
    max-width: 850px;
}
.footer {
    background: white;
    padding-top: 2rem !important;
    padding-bottom: 3rem !important;
    padding-left: 2rem;
    padding-right: 2rem;
    border-top: 1px solid #e5e7eb;
    width: 100vw;
    margin-left: calc(-50vw + 50%) !important;
    margin-bottom: -1rem !important; 
    margin-top: auto !important;
    box-sizing: border-box;
}
/* Supprime l'espacement Gradio (16 px) entre le contenu principal et le pied de page */
.main-content + .footer {
    margin-top: calc(-1 * var(--layout-gap, 16px)) !important;
}
footer.svelte-17lrt0r, footer.svelte-1rjryqp, footer {
    display: none !important;
}
.auth-links {
    display: flex;
    justify-content: center;
    align-items: center;
    margin-top: 12px !important;
}
.auth-links button {
    background: none !important;
    border: none !important;
    box-shadow: none !important;
    color: #111111 !important;
    text-decoration: underline !important;
    font-size: 12px !important;
    padding: 0 !important;
    min-width: 0 !important;
}
.status-msg { min-height: 20px; font-size: 13px; margin-top: 8px; }
.status-msg.error { color: #d64545 !important; }
.status-msg.ok { color: #2e8b57 !important; font-weight: 600; }
.hidden-btn { display: none !important; }

/* --- Cacher la boîte de chargement Processing --- */
.progress-text { display: none !important; }
div[class*="progress-text"] { display: none !important; }

/* --- Conversation Page CSS --- */
#conv-page {
    display: flex;
    flex-direction: row;
    align-items: stretch !important;
    width: 100vw;
    margin-left: calc(-50vw + 50%) !important;
    height: calc(100vh - 73px); /* Hauteur de l'en-tête compact */
    background: #f8f9fa;
    margin-top: 0 !important;
    gap: 0 !important;
}
.main-content {
    gap: 0 !important;
    padding-top: 0 !important;
    padding-bottom: 0 !important;
}
/* Bouton « Conversations » : panneau d'historique masqué */
body.nsql-sidebar-hidden #conv-sidebar {
    display: none !important;
}
#conv-sidebar {
    width: 260px;
    flex: 0 0 260px;
    background: #fafafa;
    border-right: 1px solid #e5e7eb;
    display: flex;
    flex-direction: column;
    padding: 16px;
    height: 100%;
    min-height: 0;
    overflow: hidden;
}
#conv-main {
    flex-grow: 1;
    display: flex;
    flex-direction: column;
    background: white;
    padding: 24px;
    height: 100%;
    min-height: 0;
    overflow: hidden;
}
#conv-chat {
    flex-grow: 1;
    min-height: 0;
    overflow-y: auto;
    margin-bottom: 16px;
}
/* Affichage propre des boutons de feedback (pouce haut / bas) sur les réponses de l'IA */
#conv-chat .message-buttons-user { display: none !important; }
#conv-chat .message-buttons {
    display: flex !important;
    flex-direction: row-reverse !important;
    justify-content: flex-end !important;
    gap: 6px;
    margin-top: 6px;
}
#conv-chat .message-row:has(.nsql-error-msg) .message-buttons,
#conv-chat .message-wrap:has(.nsql-error-msg) .message-buttons,
#conv-chat .message-row:has(.typing-indicator) .message-buttons,
#conv-chat .message-wrap:has(.typing-indicator) .message-buttons {
    display: none !important;
}
#conv-input-row:has(textarea[disabled], input[disabled]) .send-btn {
    opacity: 0.45 !important;
    pointer-events: none !important;
    cursor: not-allowed !important;
}
/* Bouton « œil » des champs mot de passe */
.nsql-eye-host { position: relative; }
.nsql-eye-host input[data-nsql-eye] { padding-right: 44px !important; }
.nsql-eye-btn {
    position: absolute;
    right: 8px;
    top: 50%;
    transform: translateY(-50%);
    z-index: 5;
    width: 30px;
    height: 30px;
    min-width: 0;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 0 !important;
    margin: 0 !important;
    border: none !important;
    border-radius: 6px;
    background: transparent !important;
    box-shadow: none !important;
    color: #6b7280;
    cursor: pointer;
}
.nsql-eye-btn:hover, .nsql-eye-btn:focus-visible { color: #111827; background: #f3f4f6 !important; }
.nsql-eye-btn svg { width: 18px; height: 18px; display: block; }
/* Corbeille native (« Effacer la conversation ») du Chatbot supprimée */
#conv-chat .icon-button-wrapper.top-panel { display: none !important; }
/* Mode « Sans SQL » : les blocs SQL sont masqués à l'affichage uniquement */
body.nsql-hide-sql #conv-chat .code_wrap:has(code.language-sql) { display: none !important; }
/* … et les confirmations « Requête contrôlée » / « Réponse vérifiée » (pas les avertissements) */
body.nsql-hide-sql #conv-chat .nsql-check-note { display: none !important; }
/* Indicateur « l'IA rédige sa réponse » (message temporaire) : texte, barre et temps écoulé */
.typing-indicator {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 340px;
    max-width: 100%;
    padding: 4px 2px;
    font-size: 13px;
    color: #6b7280;
}
.typing-indicator .typing-label { white-space: nowrap; }
.typing-indicator .typing-bar {
    position: relative;
    flex: 1 1 80px;
    height: 4px;
    min-width: 40px;
    border-radius: 9999px;
    background: #e5e7eb;
    overflow: hidden;
}
.typing-indicator .typing-bar::after {
    content: "";
    position: absolute;
    top: 0;
    bottom: 0;
    width: 40%;
    border-radius: 9999px;
    background: #374151;
    animation: nsql-loading-bar 1.4s infinite ease-in-out;
}
.typing-indicator .typing-timer {
    min-width: 34px;
    text-align: right;
    font-variant-numeric: tabular-nums;
}
@keyframes nsql-loading-bar {
    0% { left: -40%; }
    100% { left: 100%; }
}
/* Message de bienvenue (placeholder du Chatbot quand la discussion est vide) */
#conv-chat .placeholder-content, #conv-chat .placeholder {
    width: 100%;
}
#conv-chat .welcome-box {
    box-shadow: none !important;
}
/* Champ de saisie : une seule bulle arrondie, sans cadre intérieur */
#conv-input-row {
    position: relative;
    border: 1px solid #e5e7eb;
    border-radius: 24px;
    background: #ffffff;
    align-items: center;
    padding: 4px 8px;
    box-shadow: 0 2px 6px rgba(0,0,0,0.05);
    gap: 0 !important;
    flex-wrap: nowrap !important;
}
#conv-input-row > .block,
#conv-input-row label,
#conv-input-row .input-container {
    border: none !important;
    box-shadow: none !important;
    background: transparent !important;
}
#conv-input-row > .block {
    padding: 0 !important;
}
#conv-input-row textarea {
    border: none !important;
    box-shadow: none !important;
    background: transparent !important;
    padding-top: 12px !important;
}
/* Trait vertical entre le texte et le bouton d'envoi */
#conv-input-row .send-btn {
    position: relative;
    margin-left: 21px !important;
    overflow: visible !important;
}
#conv-input-row .send-btn::before {
    content: "";
    position: absolute;
    left: -12px;
    top: 4px;
    bottom: 4px;
    width: 1px;
    background: #d1d5db;
}
#conv-input-row .send-btn {
    border-radius: 50% !important;
    width: 36px !important;
    height: 36px !important;
    min-width: 36px !important;
    padding: 0 !important;
    margin-right: 4px !important;
    display: flex;
    justify-content: center;
    align-items: center;
    background: #111827 !important;
    color: white !important;
    border: none !important;
    flex: 0 0 36px !important;
}
/* Encadré de feedback utilisateur pour correction */
#feedback-box-row {
    position: relative;
    border: 1px solid #f59e0b;
    border-radius: 16px;
    background: #fffbeb;
    padding: 6px 12px;
    align-items: center;
    margin-bottom: 8px;
    gap: 8px !important;
}
#feedback-box-row .feedback-btn {
    background: #d97706 !important;
    color: white !important;
    border-radius: 12px !important;
    font-weight: 500 !important;
    font-size: 0.875rem !important;
    padding: 4px 12px !important;
    border: none !important;
}
#feedback-box-row .cancel-btn {
    background: transparent !important;
    color: #92400e !important;
    border: none !important;
    font-size: 1.1rem !important;
    cursor: pointer !important;
    padding: 0 6px !important;
}
.sidebar-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-weight: 600;
    margin-bottom: 16px;
}
.new-chat-btn {
    width: 100% !important;
    height: 38px !important;
    margin-bottom: 16px !important;
    border: 1px solid #d1d5db !important;
    border-radius: 8px !important;
    background: #ffffff !important;
    color: #111827 !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    box-shadow: none !important;
    flex: 0 0 auto !important;
}
.new-chat-btn:hover {
    background: #f3f4f6 !important;
}
/* --- Liste des conversations (HTML) --- */
#conv-sidebar .block.conv-list {
    flex: 1 1 0% !important;
    height: 100% !important;
    min-height: 0 !important;
    overflow-y: auto !important;
    overflow-x: hidden !important;
    padding: 0 !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: flex-start !important;
}
#conv-sidebar .block.conv-list .prose {
    width: 100% !important;
    flex: 0 0 auto !important;
    height: auto !important;
    min-height: 0 !important;
    overflow: visible !important;
    display: block !important;
}
.conv-group-title {
    font-size: 12px;
    color: #6b7280;
    margin: 12px 0 6px 4px;
}
.conv-group-title:first-child { margin-top: 0; }
.conv-empty {
    font-size: 13px;
    color: #9ca3af;
    padding: 8px 4px;
}
.conv-usage {
    border-top: 1px solid #e5e7eb;
    color: #6b7280;
    font-size: 12px;
    line-height: 1.7;
    margin-top: 12px;
    padding: 10px 4px 4px;
}
.conv-usage strong { color: #374151; }
.conv-item {
    position: relative;
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 8px 6px 8px 12px;
    border-radius: 8px;
    cursor: pointer;
    font-size: 13px;
    color: #374151;
    margin-bottom: 2px;
    outline: none;
}
.conv-item:hover, .conv-item:focus-visible { background: #eef0f3; }
.conv-item.active { background: #e5e7eb; font-weight: 600; color: #111827; }
.conv-title {
    flex: 1 1 auto;
    min-width: 0;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.conv-rename-input {
    flex: 1 1 auto;
    min-width: 0;
    font-size: 13px;
    padding: 2px 6px;
    border: 1px solid #9ca3af;
    border-radius: 6px;
    background: #ffffff;
}
.conv-menu-btn {
    flex: 0 0 auto;
    visibility: hidden;
    width: 26px;
    height: 26px;
    border: none;
    border-radius: 6px;
    background: transparent;
    color: #4b5563;
    font-size: 16px;
    line-height: 1;
    cursor: pointer;
}
.conv-item:hover .conv-menu-btn,
.conv-item:focus-within .conv-menu-btn,
.conv-item.menu-open .conv-menu-btn { visibility: visible; }
.conv-menu-btn:hover { background: #d1d5db; }
/* Neutralise les marges/paddings « prose » de Gradio : « ⋯ » centré verticalement
   avec le titre et calé à droite dans la même colonne, quel que soit le titre. */
.conv-list .conv-item .conv-menu-btn {
    margin: 0 !important;
    padding: 0 !important;
    width: 26px !important;
    min-width: 26px !important;
    height: 26px !important;
    flex: 0 0 26px !important;
    display: inline-flex !important;
    align-items: center !important;
    justify-content: center !important;
    align-self: center !important;
    margin-left: auto !important;
    line-height: 1 !important;
}
.conv-list .conv-item .conv-menu button {
    margin: 0 !important;
}
/* Écrans tactiles (pas de survol) : le menu « ⋯ » reste accessible */
@media (hover: none) {
    .conv-menu-btn { visibility: visible; }
}
.conv-menu {
    display: none;
    position: fixed;
    z-index: 9999;
    min-width: 140px;
    padding: 4px;
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.12);
}
.conv-item.menu-open .conv-menu { display: block; }
.conv-menu button {
    display: block;
    width: 100%;
    text-align: left;
    padding: 7px 10px;
    border: none;
    border-radius: 6px;
    background: transparent;
    font-size: 13px;
    font-weight: 400;
    color: #111827;
    cursor: pointer;
}
.conv-menu button:hover { background: #f3f4f6; }
.conv-menu button.danger { color: #dc2626; }
.conv-menu button.danger:hover { background: #fef2f2; }
.profile-link-btn {
    background: none !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    color: inherit !important;
    min-width: 0 !important;
    text-align: left !important;
}
.header-profile-row {
    display: flex !important;
    align-items: center !important;
    justify-content: flex-end !important;
    gap: 10px !important;
    margin: 0 !important;
    padding: 0 !important;
    flex-wrap: nowrap !important;
}
/* Nom de l'utilisateur centré dans l'en-tête (horizontalement et verticalement) */
.block.header-user-html {
    position: absolute !important;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    width: auto !important;
    max-width: 40vw;
    pointer-events: none;
    z-index: 1;
}
.prose.header-user-html {
    position: static !important;
    transform: none !important;
}
.header-user-name {
    display: block;
    font-size: 18px;
    font-weight: 600;
    color: #111827;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.header-btn {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
    height: 40px !important;
    padding: 0 18px !important;
    font-size: 14px !important;
    font-weight: 500 !important;
    border-radius: 8px !important;
    white-space: nowrap !important;
    align-self: center !important;
}
.system-status-container {
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 16px !important;
    font-size: 12px !important;
    color: #4b5563 !important;
    padding: 6px 14px !important;
    background: #f9fafb !important;
    border: 1px solid #e5e7eb !important;
    border-radius: 6px !important;
    width: fit-content !important;
    margin: 0 2rem 0 auto !important;
}
.status-indicator {
    display: flex !important;
    align-items: center !important;
    gap: 6px !important;
    white-space: nowrap !important;
}
.status-dot {
    width: 8px !important;
    height: 8px !important;
    border-radius: 50% !important;
    display: inline-block !important;
}
.status-dot-online {
    background-color: #10b981 !important;
    box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.2) !important;
}
.status-dot-offline {
    background-color: #ef4444 !important;
    box-shadow: 0 0 0 2px rgba(239, 68, 68, 0.2) !important;
}
.welcome-box {
    text-align: center !important;
    max-width: 680px !important;
    margin: 16px auto !important;
    padding: 24px !important;
    background: #ffffff !important;
    border: 1px solid #e5e7eb !important;
    border-radius: 12px !important;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05) !important;
}
.welcome-title {
    font-size: 20px !important;
    font-weight: 600 !important;
    color: #111827 !important;
    margin: 0 !important;
}
.chat-toolbar {
    display: flex !important;
    justify-content: space-between !important;
    align-items: center !important;
    margin-bottom: 8px !important;
    padding-bottom: 6px !important;
    border-bottom: 1px solid #f3f4f6 !important;
}
.view-mode-toggle .wrap {
    display: flex !important;
    flex-direction: row !important;
    gap: 6px !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
}
.view-mode-toggle label {
    font-size: 12px !important;
    padding: 4px 10px !important;
    border-radius: 6px !important;
    border: 1px solid #e5e7eb !important;
    background: #ffffff !important;
    cursor: pointer !important;
}
.view-mode-toggle label.selected {
    background: #374151 !important;
    color: #ffffff !important;
    font-weight: 500 !important;
}
.csv-download-btn {
    font-size: 12px !important;
    padding: 4px 12px !important;
    background: #111827 !important;
    color: #ffffff !important;
    border-radius: 6px !important;
    border: none !important;
    flex: 0 0 auto !important;
    width: auto !important;
}
.csv-download-btn:disabled, .csv-download-btn[disabled] {
    background: #e5e7eb !important;
    color: #9ca3af !important;
    cursor: not-allowed !important;
}
/* Radios à gauche, bouton CSV calé à droite, alignés verticalement */
.chat-toolbar { flex-wrap: nowrap !important; }
.chat-toolbar-left { justify-content: flex-start !important; align-items: center !important; }
.chat-toolbar-right { justify-content: flex-end !important; align-items: center !important; }
.clear-all-convs-btn {
    font-size: 11px !important;
    padding: 6px 10px !important;
    margin-top: 8px !important;
    color: #6b7280 !important;
    background: transparent !important;
    border: 1px dashed #d1d5db !important;
    width: 100% !important;
    cursor: pointer !important;
}
.clear-all-convs-btn:hover {
    color: #dc2626 !important;
    border-color: #dc2626 !important;
    background: #fef2f2 !important;
}
"""

theme = gr.themes.Default(
    primary_hue="gray",
    neutral_hue="slate",
).set(
    body_background_fill="#f8f9fa",
    block_background_fill="#ffffff",
    block_border_color="#e5e7eb",
    block_border_width="1px",
    block_shadow="none",
    button_primary_background_fill="#374151",
    button_primary_background_fill_hover="#1f2937",
    button_primary_text_color="#ffffff",
    button_cancel_background_fill="#ef4444",
    button_cancel_background_fill_hover="#dc2626",
    button_cancel_text_color="#ffffff",
    color_accent_soft="#f3f4f6",
)

def _status_html(message: str, ok: bool) -> str:
    if not message:
        return ""
    css_class = "status-msg ok" if ok else "status-msg error"
    return f'<div class="{css_class}">{message}</div>'

_FRENCH_MONTHS = {
    1: "janv.", 2: "févr.", 3: "mars", 4: "avr.", 5: "mai", 6: "juin",
    7: "juil.", 8: "août", 9: "sept.", 10: "oct.", 11: "nov.", 12: "déc."
}

def _header_user_html(user: Optional[User]) -> str:
    if not user:
        return ""
    full_name = html.escape(getattr(user, "full_name", "") or "Utilisateur")
    return f'<span class="header-user-name">{full_name}</span>'

def _profile_card_html(user, stats=None) -> str:
    if not user:
        return (
            '<div class="profile-header">\n'
            '    <div class="profile-role">Erreur de chargement</div>\n'
            '</div>'
        )
    prenom = " ".join((getattr(user, "prenom", "") or "").split())
    nom = " ".join((getattr(user, "nom", "") or "").split())
    full_name = f"{prenom} {nom}".strip() or "Utilisateur"

    if prenom and nom:
        clean_prenom = re.sub(r"\s+", "-", prenom.lower())
        clean_nom = re.sub(r"\s+", "-", nom.lower())
        identifiant = f"{clean_prenom}.{clean_nom}"
    else:
        nom_util = getattr(user, "nom_util", "") or ""
        identifiant = nom_util.strip(".") or full_name.lower().replace(" ", "-") or "utilisateur"

    escaped_full_name = html.escape(full_name)
    escaped_id = html.escape(identifiant)

    # Activity stats
    if stats is None:
        try:
            nom_util = getattr(user, "nom_util", "")
            if nom_util:
                stats = ConversationStorage().get_user_activity_stats(nom_util)
            else:
                stats = {}
        except Exception:
            stats = {}

    conv_count = 0
    question_count = 0
    if isinstance(stats, dict):
        conv_count = stats.get("conversations", stats.get("total_conversations", 0)) or 0
        question_count = stats.get("questions", stats.get("total_questions", 0)) or 0

    # Member since date
    created_at = getattr(user, "created_at", None)
    if created_at is None:
        created_at = datetime.now()
    elif isinstance(created_at, str):
        try:
            created_at = datetime.fromisoformat(created_at)
        except Exception:
            try:
                created_at = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
            except Exception:
                created_at = datetime.now()

    formatted_date = f"{created_at.day} {_FRENCH_MONTHS.get(created_at.month, '')} {created_at.year}"

    stats_html = (
        '    <div class="profile-stats-grid">\n'
        '        <div class="profile-stat-box">\n'
        f'            <div class="profile-stat-value">{conv_count}</div>\n'
        '            <div class="profile-stat-label">Conversations</div>\n'
        '        </div>\n'
        '        <div class="profile-stat-box">\n'
        f'            <div class="profile-stat-value">{question_count}</div>\n'
        '            <div class="profile-stat-label">Questions posées</div>\n'
        '        </div>\n'
        '        <div class="profile-stat-box">\n'
        f'            <div class="profile-stat-value">{formatted_date}</div>\n'
        '            <div class="profile-stat-label">Membre depuis</div>\n'
        '        </div>\n'
        '    </div>'
    )

    initials = html.escape(_profile_initials(prenom, nom))
    avatar_color = _avatar_color(identifiant)
    return (
        '<div class="profile-header">\n'
        '  <div class="profile-ident">\n'
        f'    <div class="profile-initials" style="background:{avatar_color}" aria-hidden="true">{initials}</div>\n'
        '    <div>\n'
        f'      <div class="profile-name">{escaped_full_name}</div>\n'
        f'      <div class="profile-role"><span class="profile-id">{escaped_id}</span></div>\n'
        '    </div>\n'
        '  </div>\n'
        f'{stats_html}\n'
        '</div>'
    )

_profile_card_md = _profile_card_html

# Couleurs de l'avatar aux initiales (texte blanc lisible sur chacune).
_AVATAR_COLORS = ("#2563eb", "#7c3aed", "#db2777", "#dc2626", "#c2410c", "#047857", "#0e7490", "#4f46e5")


def _profile_initials(prenom: str, nom: str) -> str:
    """Initiales du prénom et du nom (« Raph Deroo » -> « RD »)."""
    def first(text: str) -> str:
        return next((c for c in (text or "") if c.isalnum()), "")
    return (first(prenom) + first(nom)).upper() or "?"


def _avatar_color(seed: str) -> str:
    """Couleur stable déduite de l'identifiant (aucune image, rien n'est stocké)."""
    return _AVATAR_COLORS[sum(ord(c) for c in (seed or "")) % len(_AVATAR_COLORS)]


def _profile_section_head(title: str, description: str) -> str:
    return (
        f'<div class="profile-section-title">{html.escape(title)}</div>'
        f'<p class="profile-section-desc">{html.escape(description)}</p>'
    )


def _profile_recent_html(conversations, limit: int = 5) -> str:
    """Les dernières discussions, cliquables pour les rouvrir dans le chat."""
    if not conversations:
        return (
            '<div class="profile-recent-empty">Aucune discussion pour le moment : '
            "posez une première question depuis l'accueil.</div>"
        )
    current_year = datetime.now().year
    items = []
    for conv in conversations[:limit]:
        title = html.escape(conv.title or "Sans titre", quote=True)
        created = conv.created_at
        if isinstance(created, datetime):
            date_txt = f"{created.day} {_FRENCH_MONTHS.get(created.month, '')}"
            if created.year != current_year:
                date_txt += f" {created.year}"
        else:
            date_txt = ""
        items.append(
            f'<button type="button" class="profile-recent-item" data-cid="{int(conv.id)}" title="{title}">'
            f'<span class="profile-recent-title">{title}</span>'
            f'<span class="profile-recent-date">{html.escape(date_txt)}</span></button>'
        )
    return '<div class="profile-recent-list">' + "".join(items) + "</div>"


def create_results_csv(results: list[dict]) -> str | None:
    """Generate a temporary CSV file formatted for Excel."""
    if not results:
        return None
    tmp = tempfile.NamedTemporaryFile(
        delete=False, suffix=".csv", prefix="natursql_export_", mode="w", encoding="utf-8-sig", newline=""
    )
    headers = list(results[0].keys())
    writer = csv.DictWriter(tmp, fieldnames=headers, delimiter=";")
    writer.writeheader()
    for row in results:
        safe_row = {
            k: ("'" + v if isinstance(v, str) and v and v[0] in ("=", "+", "-", "@", "\t", "\r") else v)
            for k, v in row.items()
        }
        writer.writerow(safe_row)
    tmp.close()
    return tmp.name


def _status_badges_html() -> str:
    """Return HTML status indicators for MariaDB and Ollama without emoji."""
    status = get_system_status()
    db_ok = status.get("mariadb", False)
    ollama_ok = status.get("ollama", False)

    db_class = "status-dot-online" if db_ok else "status-dot-offline"
    db_text = "En ligne" if db_ok else "Hors ligne"
    if db_ok and not status.get("mariadb_queries", True):
        db_text += " — accès aux requêtes à configurer"

    ollama_class = "status-dot-online" if ollama_ok else "status-dot-offline"
    ollama_text = "Pret" if ollama_ok else "Indisponible"

    return (
        '<div class="system-status-container">\n'
        '    <div class="status-indicator">\n'
        f'        <span class="status-dot {db_class}"></span>\n'
        f'        <span>Base de donnees (MariaDB) : {db_text}</span>\n'
        '    </div>\n'
        '    <div class="status-indicator">\n'
        f'        <span class="status-dot {ollama_class}"></span>\n'
        f'        <span>Serveur IA (Ollama) : {ollama_text}</span>\n'
        '    </div>\n'
        '</div>'
    )


def _welcome_banner_html(user=None) -> str:
    """Message d'accueil affiché dans le chat vide."""
    prenom = getattr(user, "prenom", "") if user else ""
    prenom_str = html.escape(prenom.strip()) if prenom else "Utilisateur"
    return (
        '<div class="welcome-box">\n'
        f'    <h2 class="welcome-title">Bienvenue {prenom_str}</h2>\n'
        '</div>'
    )


def get_conv_period(dt: datetime) -> str:
    """Classify conversation creation date into period categories."""
    diff = (datetime.now().date() - dt.date()).days
    if diff == 0:
        return "Aujourd'hui"
    elif diff <= 7:
        return "7 derniers jours"
    return "Plus ancien"


def _sql_block(sql: str) -> str:
    """Bloc Markdown numéroté affichant la requête SQL générée."""
    lines = sql.strip().split("\n")
    code_lines = [f"{i+1:>3} │ {line}" for i, line in enumerate(lines)]
    return f"```sql\n{chr(10).join(code_lines)}\n```"


def _quiet_note(text: str) -> str:
    """Ligne de confirmation « ✔ » : masquée côté navigateur en mode « Sans SQL » (classe nsql-check-note).

    `text` est déjà échappé. Les avertissements « ⚠ » et la demande de précision ne
    passent pas par ici : ils restent toujours visibles.
    """
    return f'<p class="nsql-check-note"><em>{text}</em></p>'


_LEGACY_CHECK_NOTE_RE = re.compile(r"(?m)^\*(✔ [^\n]*)\*[ \t]*$")


def _tag_check_notes(content: str) -> str:
    """Marque les lignes « ✔ … » des anciens messages enregistrés sans la classe de masquage."""
    return _LEGACY_CHECK_NOTE_RE.sub(lambda m: _quiet_note(html.escape(m.group(1))), content)


def _verification_note(verification) -> str | None:
    """Ligne affichée sous la synthèse selon le verdict du vérificateur."""
    status = getattr(verification, "status", None)
    detail = html.escape(getattr(verification, "detail", "") or "")
    if status == VERIFICATION_OK:
        return _quiet_note("✔ Réponse vérifiée : cohérente avec les données obtenues.")
    if status == VERIFICATION_CORRECTED:
        return _quiet_note("✔ Réponse vérifiée après correction d'une incohérence avec les données.")
    if status == VERIFICATION_FAILED:
        suffix = f" ({detail})" if detail else ""
        return f"*⚠ Attention : la vérification a relevé une incohérence possible avec les données{suffix}. Fiez-vous au tableau.*"
    if status == VERIFICATION_UNAVAILABLE:
        return "*Vérification de la réponse indisponible : fiez-vous au tableau.*"
    return None


def _sql_check_note(sql_check) -> str | None:
    """Ligne affichée selon le contrôle de la requête (double génération A/B)."""
    status = getattr(sql_check, "status", None)
    detail = html.escape(getattr(sql_check, "detail", "") or "")
    suffix = f" ({detail})" if detail else ""
    if status == SQL_CHECK_CONCORDANT:
        return _quiet_note("✔ Requête contrôlée : deux requêtes écrites indépendamment donnent le même résultat.")
    if status == SQL_CHECK_ARBITRATED:
        return _quiet_note(f"✔ Requête contrôlée : deux requêtes donnaient des résultats différents, la plus juste a été retenue{suffix}.")
    if status == SQL_CHECK_CORRECTED:
        return _quiet_note(f"✔ Requête corrigée après comparaison de deux requêtes différentes{suffix}.")
    if status == SQL_CHECK_AMBIGUOUS:
        clarification = html.escape(getattr(sql_check, "clarification", "") or "")
        return (
            f"**Votre question peut se comprendre de plusieurs façons.** {clarification}\n\n"
            "*Le résultat ci-dessous correspond à une seule interprétation : précisez votre question si besoin.*"
        )
    if status == SQL_CHECK_SINGLE:
        return f"*⚠ Requête non contrôlée{suffix} : fiez-vous au résultat avec prudence.*"
    if status == SQL_CHECK_UNRESOLVED:
        return "*⚠ Deux requêtes donnent des résultats différents et le contrôle n'a pas pu trancher : vérifiez le résultat.*"
    return None


def _format_duration_ms(duration_ms: float | None) -> str:
    if duration_ms is None:
        return "indisponible"
    if duration_ms < 1000:
        return f"{round(duration_ms):.0f} ms"
    return f"{duration_ms / 1000:.2f} s"


def _format_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _format_query_metrics_md(metrics) -> str:
    tokens = _format_int(metrics.total_tokens) if metrics.tokens_available else "indisponible"
    return (
        f"---\n**Temps :** {_format_duration_ms(metrics.total_duration_ms)} "
        f"&nbsp;|&nbsp; **Tokens :** {tokens}"
    )


def _format_stored_message_metrics_md(message) -> str | None:
    if all(
        value is None
        for value in (
            getattr(message, "duration_ms", None),
            getattr(message, "prompt_tokens", None),
            getattr(message, "completion_tokens", None),
            getattr(message, "total_tokens", None),
        )
    ):
        return None
    duration_ms = getattr(message, "duration_ms", None)
    total_tokens = getattr(message, "total_tokens", None)
    tokens = (
        _format_int(total_tokens)
        if total_tokens is not None
        else "indisponible"
    )
    return (
        f"---\n**Temps :** {_format_duration_ms(duration_ms)} "
        f"&nbsp;|&nbsp; **Tokens :** {tokens}"
    )


def _format_history_message_content(message) -> str:
    content = message.content
    if message.role != "assistant":
        return content
    divider = content.rfind("\n\n---\n")
    if divider >= 0 and any(
        marker in content[divider:]
        for marker in ("⏱️", "🔢", "**Temps :**", "**Tokens :**")
    ):
        content = content[:divider]
    content = _tag_check_notes(content)
    if message.sql_generated and "```sql" not in content:
        content = f"{_sql_block(message.sql_generated)}\n\n{content}"
    metrics_md = _format_stored_message_metrics_md(message)
    if metrics_md:
        content = f"{content.rstrip()}\n\n{metrics_md}"
    return content


def _format_conversation_usage_html(usage) -> str:
    total_tokens_value = getattr(usage, "total_tokens", 0)
    request_count_value = getattr(usage, "request_count", 0)
    total_duration_value = getattr(usage, "total_duration_ms", 0.0)
    total_tokens = _format_int(total_tokens_value) if isinstance(total_tokens_value, int) else "0"
    request_count = request_count_value if isinstance(request_count_value, int) else 0
    total_duration = (
        float(total_duration_value)
        if isinstance(total_duration_value, (int, float))
        else 0.0
    )
    average_duration = total_duration / request_count if request_count else 0.0
    noun = "requête" if request_count == 1 else "requêtes"
    return (
        '<div class="conv-usage">'
        f'Discussion : <strong>{request_count}</strong> {noun}<br>'
        f'Tokens discussion : <strong>{total_tokens}</strong><br>'
        f'Temps moyen : <strong>{_format_duration_ms(average_duration)}</strong>'
        "</div>"
    )


def _format_bot_response(
    sql: str | None,
    results: list[dict] | None,
    simplified: bool = False,
    summary: str | None = None,
    verification=None,
    sql_check=None,
    metrics=None,
) -> str:
    """Format query, French synthesis, check notes and SQL results table into Markdown.

    Une question hors sujet (aucune requête possible) et une recherche sans résultat ont
    chacune leur message : l'utilisateur sait s'il doit changer de question ou la préciser.
    """
    if not sql and not results:
        parts = [OFF_TOPIC_MESSAGE]
        if metrics is not None:
            parts.append(_format_query_metrics_md(metrics))
        return "\n\n".join(parts)

    no_data = has_no_data(results)
    if no_data and not summary:
        summary = NO_DATA_MESSAGE

    md_parts = []
    if sql and not simplified:
        md_parts.append(_sql_block(sql))

    check_note = _sql_check_note(sql_check)
    if check_note and getattr(sql_check, "status", None) == SQL_CHECK_AMBIGUOUS:
        md_parts.append(check_note)  # la demande de précision passe avant la synthèse
        check_note = None

    if summary:
        md_parts.append(summary.strip())

    if check_note:
        md_parts.append(check_note)

    note = _verification_note(verification)
    if note:
        md_parts.append(note)

    if results and not no_data:
        headers = list(results[0].keys())
        active_headers = []
        for h in headers:
            if any(row.get(h) is not None and str(row.get(h)).strip() != "" for row in results):
                active_headers.append(h)
        
        if not active_headers:
            active_headers = headers
            
        display_headers = [h.replace("_", " ").title() for h in active_headers]

        # Tableau Markdown des resultats
        table_lines = []
        table_lines.append("| " + " | ".join(display_headers) + " |")
        table_lines.append("|" + "|".join(["---"] * len(active_headers)) + "|")
        for i, row in enumerate(results):
            if i >= 50:
                table_lines.append(f"*... {len(results)-50} resultats supplementaires masques ...*")
                break
            r_str = []
            for h in active_headers:
                val = row.get(h)
                if val is None or str(val).strip() == "":
                    r_str.append("-")
                else:
                    r_str.append(" ".join(str(val).splitlines()).replace("|", "\\|"))
            table_lines.append("| " + " | ".join(r_str) + " |")
        md_parts.append("\n".join(table_lines))

    if metrics is not None:
        md_parts.append(_format_query_metrics_md(metrics))

    return "\n\n".join(md_parts)


# Message temporaire affiché pendant la génération d'une réponse. Il fait partie
# de l'historique affiché (et non de l'état de chargement Gradio) : aucun autre
# événement ne peut donc l'effacer avant l'arrivée de la réponse.
def _typing_html(label: str = "Réflexion en cours") -> str:
    """Indicateur de réponse en cours : étape actuelle, barre et temps écoulé.

    Le chrono est laissé vide : le script de la page le remplit, et il continue sans
    repartir de zéro quand le serveur remplace le message pour changer d'étape.
    """
    return (
        '<div class="typing-indicator" role="status" aria-label="Réponse en cours">'
        f'<span class="typing-label">{html.escape(label)}</span>'
        '<span class="typing-bar"></span>'
        '<span class="typing-timer"></span>'
        '</div>'
    )


TYPING_HTML = _typing_html()


CORRECTION_PREFIX = "[Correction demandée] :"


def _correction_rule_from_messages(messages, index) -> tuple[str, Optional[str]] | None:
    """Règle déduite d'une réponse corrigée que l'utilisateur vient de juger bonne.

    `index` est la position de la réponse « J'aime » dans la discussion. Si le message
    juste avant est une demande de correction, on renvoie (remarque de l'utilisateur,
    question d'origine) ; sinon None (réponse ordinaire : rien à retenir).
    """
    if isinstance(index, (list, tuple)):
        index = index[0] if index else None
    if not isinstance(index, int) or not 1 <= index < len(messages):
        return None
    liked, previous = messages[index], messages[index - 1]
    if liked.role != "assistant" or previous.role != "user":
        return None
    content = previous.content or ""
    if not content.startswith(CORRECTION_PREFIX):
        return None
    remark = content[len(CORRECTION_PREFIX):].strip()
    if not remark:
        return None
    question = None
    for earlier in reversed(messages[: index - 1]):
        if earlier.role == "user" and not (earlier.content or "").startswith(CORRECTION_PREFIX):
            question = earlier.content
            break
    return remark, question


def _learn_from_liked_correction(storage, conversation_id: int, index) -> bool:
    """Retient la correction pour les prochaines questions ; True si une nouvelle règle est enregistrée."""
    try:
        found = _correction_rule_from_messages(storage.get_messages(conversation_id), index)
        if found is None:
            return False
        remark, question = found
        return bool(storage.add_learned_rule(remark, question))
    except Exception:
        logger.warning("Correction non retenue (conv=%s)", conversation_id, exc_info=True)
        return False


async def _run_with_stages(coro, box: list, show):
    """Exécute `coro` et, à chaque étape signalée par le pipeline, produit `show(étape)`.

    Générateur asynchrone : l'appelant relaie chaque mise à jour à l'écran, puis lit le
    résultat dans `box[0]`. Les étapes sont des textes fixes : aucun appel à l'IA en plus.
    """
    queue: asyncio.Queue = asyncio.Queue()

    async def runner():
        stage_reporter.set(queue.put_nowait)  # propre à cette tâche : rien ne fuit ailleurs
        return await coro

    task = asyncio.ensure_future(runner())
    try:
        while True:
            getter = asyncio.ensure_future(queue.get())
            await asyncio.wait({task, getter}, return_when=asyncio.FIRST_COMPLETED)
            if getter.done():
                yield show(getter.result())
                continue
            getter.cancel()
            break
        box.append(task.result())
    finally:
        if not task.done():
            task.cancel()


def _is_typing(message: Any) -> bool:
    # Gradio peut renvoyer le contenu sous une autre forme (liste de parties,
    # HTML normalisé) : on cherche donc le marqueur plutôt qu'une égalité stricte.
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return False
    return "typing-indicator" in _message_text(message.get("content", ""))


def _format_error_msg(message: str) -> str:
    """Formate un message d'erreur avec un marqueur CSS pour masquer le feedback."""
    return f'<span class="nsql-error-msg"></span>**Erreur :** {message}'


def _message_text(raw_msg: Any) -> str:
    """Texte brut d'un message de l'historique Gradio (str, liste de parties ou tuple)."""
    if isinstance(raw_msg, list):
        return " ".join(m.get("text", str(m)) if isinstance(m, dict) else str(m) for m in raw_msg)
    if isinstance(raw_msg, tuple):
        return str(raw_msg[0]) if raw_msg else ""
    return str(raw_msg)


def _history_from_messages(messages) -> list[dict]:
    """Historique Chatbot depuis la base, SQL toujours inclus.

    L'affichage du SQL est géré côté navigateur (mode « Sans SQL » = masqué en CSS) :
    les anciens messages enregistrés sans SQL le retrouvent ici.
    """
    history = []
    for m in messages:
        content = _format_history_message_content(m)
        history.append({"role": m.role, "content": content})
    return history


_CONTEXT_QUESTION_CHARS = 300
_CONTEXT_SQL_CHARS = 500
_CONTEXT_ANSWER_CHARS = 400
# Éléments d'affichage d'une réponse enregistrée, inutiles pour comprendre la suite.
_ANSWER_DECORATION_RE = re.compile(
    r'```sql.*?```|<p class="nsql-check-note">.*?</p>|^\*[✔⚠][^\n]*$|\n---\n.*\Z',
    re.DOTALL | re.MULTILINE,
)


def _conversation_turns(messages) -> list[ConversationTurn]:
    """Échanges passés d'une discussion, raccourcis pour être transmis à l'IA.

    La réponse commence par la synthèse (ou la demande de précision) : c'est elle qui
    est gardée en priorité. Les messages d'erreur sont écartés, pas la question posée.
    """
    turns: list[ConversationTurn] = []
    for message in messages:
        content = message.content or ""
        if message.role == "user":
            turns.append(ConversationTurn(content[:_CONTEXT_QUESTION_CHARS]))
        elif turns and "nsql-error-msg" not in content:
            answer = _ANSWER_DECORATION_RE.sub("", content).strip()
            turns[-1] = ConversationTurn(
                turns[-1].question,
                (message.sql_generated or "")[:_CONTEXT_SQL_CHARS],
                answer[:_CONTEXT_ANSWER_CHARS],
            )
    return turns


def _conv_list_html(
    conversations, active_cid: Optional[int] = None, usage=None
) -> str:
    """Liste HTML de l'historique, groupée par période, avec un menu « ⋯ » par discussion."""
    if not conversations:
        return '<div class="conv-empty">Aucune discussion pour le moment.</div>'
    parts = []
    current_group = None
    for conv in conversations:
        group = get_conv_period(conv.created_at) if isinstance(conv.created_at, datetime) else "Plus ancien"
        if group != current_group:
            parts.append(f'<div class="conv-group-title">{html.escape(group)}</div>')
            current_group = group
        title = html.escape(conv.title or "Sans titre", quote=True)
        active = " active" if conv.id == active_cid else ""
        parts.append(
            f'<div class="conv-item{active}" data-cid="{int(conv.id)}" data-title="{title}" '
            f'role="button" tabindex="0" title="{title}">'
            f'<span class="conv-title">{title}</span>'
            '<button type="button" class="conv-menu-btn" aria-label="Options de la discussion">⋯</button>'
            '<div class="conv-menu" role="menu">'
            '<button type="button" data-conv-action="rename" role="menuitem">Renommer</button>'
            '<button type="button" data-conv-action="delete" class="danger" role="menuitem">Supprimer</button>'
            '</div></div>'
        )
    if active_cid is not None:
        parts.append(_format_conversation_usage_html(usage))
    return "".join(parts)


# Discussion affichée dans chaque onglet ouvert (clé : session Gradio).
# Une réponse qui arrive après un changement de discussion (« + », clic sur
# l'historique) est enregistrée en base mais n'écrase pas la discussion affichée.
_SESSION_VIEWS: dict[str, dict[str, Any]] = {}


def _view(request: Optional[gr.Request]) -> dict[str, Any]:
    key = getattr(request, "session_hash", None) or "__no_session__"
    return _SESSION_VIEWS.setdefault(key, {"token": 0, "cid": None, "pending": set()})


def _set_view(request: Optional[gr.Request], cid: Optional[int]) -> None:
    view = _view(request)
    view["token"] += 1
    view["cid"] = cid


def _forget_view(request: Optional[gr.Request]) -> None:
    _SESSION_VIEWS.pop(getattr(request, "session_hash", None) or "__no_session__", None)


def build_app():
    auth_service = AuthService()
    conv_storage = ConversationStorage()
    conv_storage.ensure_schema()

    with gr.Blocks(title="NaturSQL Profile") as demo:
        session_user = gr.State(None)
        current_conv_id = gr.State(None)

        # En-tête (Header)
        with gr.Column(elem_classes=["header"]):
            with gr.Row(elem_classes=["header-bar"]):
                gr.HTML(logo_html, scale=1)
                # Nom centré dans l'en-tête (positionné en CSS, vide si déconnecté)
                header_user_name = gr.HTML(elem_classes=["header-user-html"])
                with gr.Row(elem_classes=["header-profile-row"], visible=False) as header_profile_container:
                    conversations_btn = gr.Button("Accueil", variant="secondary", elem_classes=["header-btn"])
                    go_to_profile_btn = gr.Button("Mon Profil", variant="secondary", elem_classes=["header-btn"])

        # Contenu principal
        with gr.Column(elem_classes=["main-content"]):
            
            # --- Page de Connexion ---
            with gr.Column(visible=True) as signin_page:
                with gr.Column(elem_classes=["auth-card"]):
                    gr.Markdown("### Sign In", elem_classes=["text-center"])
                    gr.HTML('<div style="font-size:11px;color:#888;margin:-6px 0 10px 0;">Tous les champs sont obligatoires.</div>')
                    
                    signin_first_name = gr.Textbox(label="Prénom *", placeholder="Jean")
                    signin_last_name = gr.Textbox(label="Nom *", placeholder="Dupont")
                    signin_password = gr.Textbox(label="Mot de passe *", type="password", placeholder="Mot de passe")
                    
                    signin_status = gr.HTML()
                    signin_button = gr.Button("Se connecter", variant="primary")
                    
                    with gr.Row(elem_classes=["auth-links"]):
                        go_to_signup = gr.Button("Créer un compte")
            
            # --- Page d'Inscription ---
            with gr.Column(visible=False) as signup_page:
                with gr.Column(elem_classes=["auth-card"]):
                    gr.Markdown("### Sign Up", elem_classes=["text-center"])
                    gr.HTML('<div style="font-size:11px;color:#888;margin:-6px 0 10px 0;">Tous les champs sont obligatoires.</div>')
                    
                    signup_first_name = gr.Textbox(label="Prénom *", placeholder="Jean")
                    signup_last_name = gr.Textbox(label="Nom *", placeholder="Dupont")
                    signup_password = gr.Textbox(label="Mot de passe *", type="password", placeholder="Mot de passe", info="8 caractères min., 1 majuscule, 1 chiffre, 1 caractère spécial.")
                    signup_confirm = gr.Textbox(label="Confirmer le mot de passe *", type="password", placeholder="Confirmer le mot de passe")
                    
                    signup_rgpd = gr.Checkbox(
                        label="J'ai lu et j'accepte la politique de confidentialité et les CGU *",
                        value=False,
                        elem_id="signup-rgpd-cb"
                    )
                    gr.HTML('<div style="font-size:11px;color:#6b7280;margin:-8px 0 12px 2px;">En cochant cette case, vous consentez au traitement de vos données conformément aux <a href="#" onclick="document.getElementById(\'btn-show-privacy\').click(); return false;" style="text-decoration:underline;color:#2563eb;">politique de confidentialité</a> et <a href="#" onclick="document.getElementById(\'btn-show-cgu\').click(); return false;" style="text-decoration:underline;color:#2563eb;">CGU</a> de NaturSQL.</div>')

                    signup_status = gr.HTML()
                    signup_button = gr.Button("S'inscrire", variant="primary")
                    
                    with gr.Row(elem_classes=["auth-links"]):
                        go_to_signin = gr.Button("Se connecter")

            # --- Page de Profil : une seule colonne ---
            with gr.Column(visible=False, elem_id="profile-page") as profile_page:
                with gr.Row(elem_classes=["profile-topbar"]):
                    btn_back_to_conv = gr.Button("← Retour aux conversations", variant="secondary", size="sm")
                    disconnect_button = gr.Button("Se déconnecter", variant="stop", size="sm")
                profile_info = gr.HTML(
                    value='<div class="profile-header"><div class="profile-role">Chargement du profil...</div></div>',
                    elem_classes=["profile-hero"],
                )
                with gr.Column(elem_classes=["profile-main"]):
                        profile_status = gr.HTML(elem_classes=["profile-status"])

                        with gr.Column(elem_classes=["profile-panel"]):
                            gr.HTML(_profile_section_head(
                                "Informations personnelles",
                                "Votre prénom et votre nom servent aussi d'identifiants de connexion.",
                            ))
                            with gr.Row():
                                edit_first_name = gr.Textbox(label="Prénom *", placeholder="Jean", lines=1, max_lines=1, scale=1)
                                edit_last_name = gr.Textbox(label="Nom *", placeholder="Dupont", lines=1, max_lines=1, scale=1)
                            with gr.Row(elem_classes=["profile-actions-row"]):
                                cancel_profile_button = gr.Button("Annuler", variant="secondary")
                                save_profile_button = gr.Button("Enregistrer", variant="primary")

                        with gr.Column(elem_classes=["profile-panel"]):
                            gr.HTML(_profile_section_head(
                                "Activité récente",
                                "Vos dernières discussions : cliquez sur l'une d'elles pour la rouvrir.",
                            ))
                            profile_recent = gr.HTML(_profile_recent_html([]))
                            with gr.Row(elem_classes=["profile-actions-row"]):
                                btn_start_clear_history = gr.Button("Effacer mon historique", variant="secondary", size="sm")
                            with gr.Column(visible=False, elem_classes=["delete-confirm-box"]) as clear_history_confirm:
                                gr.Markdown("**Effacer tout votre historique ?** Toutes vos discussions seront supprimées définitivement. Votre compte est conservé.")
                                with gr.Row(elem_classes=["profile-actions-row"]):
                                    btn_cancel_clear_history = gr.Button("Annuler", variant="secondary")
                                    btn_confirm_clear_history = gr.Button("Oui, tout effacer", variant="stop")

                        with gr.Column(elem_classes=["profile-panel"]):
                            gr.HTML(_profile_section_head(
                                "Sécurité",
                                "Changez votre mot de passe. Le nouveau sera demandé à la prochaine connexion.",
                            ))
                            with gr.Accordion("Changer de mot de passe", open=False, elem_classes=["profile-accordion"]) as password_accordion:
                                current_pwd_input = gr.Textbox(label="Mot de passe actuel *", type="password", placeholder="••••••••")
                                new_pwd_input = gr.Textbox(
                                    label="Nouveau mot de passe *",
                                    type="password",
                                    placeholder="••••••••",
                                    info="8 caractères min., 1 majuscule, 1 chiffre, 1 caractère spécial",
                                )
                                confirm_pwd_input = gr.Textbox(label="Confirmer le nouveau mot de passe *", type="password", placeholder="••••••••")
                                btn_submit_pwd = gr.Button("Mettre à jour le mot de passe", variant="primary")

                        with gr.Column(elem_classes=["danger-zone"]) as danger_zone_section:
                            gr.HTML(
                                '<div class="danger-zone-title">Supprimer le compte</div>'
                                '<div class="danger-zone-desc">La suppression de votre compte efface définitivement toutes vos conversations et données associées.</div>'
                            )
                            btn_start_delete_account = gr.Button("Supprimer mon compte", variant="stop", size="sm")

                            with gr.Column(visible=False, elem_classes=["delete-confirm-box"]) as delete_confirm_section:
                                gr.Markdown("**Attention :** cette action est irréversible. Pour confirmer la suppression définitive de votre compte, saisissez votre mot de passe.")
                                delete_password_input = gr.Textbox(label="Mot de passe de confirmation *", type="password", placeholder="••••••••")
                                with gr.Row(elem_classes=["profile-actions-row"]):
                                    btn_cancel_delete_account = gr.Button("Annuler", variant="secondary")
                                    btn_confirm_delete_account = gr.Button("Confirmer la suppression définitive", variant="stop")

            # --- Pages Légales ---
            with gr.Column(visible=False, elem_classes=["profile-card"]) as legal_mentions_page:
                gr.Markdown(load_markdown("mentions-legales.md"))
                btn_back_1 = gr.Button("Retour")
                
            with gr.Column(visible=False, elem_classes=["profile-card"]) as legal_privacy_page:
                gr.Markdown(load_markdown("politique-confidentialite.md"))
                btn_back_2 = gr.Button("Retour")
                
            with gr.Column(visible=False, elem_classes=["profile-card"]) as legal_cgu_page:
                gr.Markdown(load_markdown("conditions-generales-utilisation.md"))
                btn_back_3 = gr.Button("Retour")

            with gr.Column(visible=False, elem_classes=["profile-card"]) as legal_registry_page:
                gr.Markdown(load_markdown("registre-traitements.md"))
                btn_back_4 = gr.Button("Retour")

            # --- Page de Conversation ---
            with gr.Column(visible=False, elem_id="conv-page") as conversation_page:
                with gr.Column(elem_id="conv-sidebar"):
                    new_chat_btn = gr.Button("+ Nouvelle conversation", elem_classes=["new-chat-btn"])
                    conv_list_html = gr.HTML(_conv_list_html([]), elem_classes=["conv-list"])

                with gr.Column(elem_id="conv-main"):
                    with gr.Row(elem_classes=["chat-toolbar"]):
                        with gr.Row(elem_classes=["chat-toolbar-left"]):
                            view_mode = gr.Radio(
                                choices=["Avec SQL", "Sans SQL"],
                                value="Avec SQL",
                                label="",
                                container=False,
                                elem_classes=["view-mode-toggle"],
                            )
                        with gr.Row(elem_classes=["chat-toolbar-right"]):
                            csv_download_btn = gr.DownloadButton(
                                "Telecharger en CSV",
                                size="sm",
                                # Toujours visible, grisé tant qu'aucun résultat n'est exportable
                                interactive=False,
                                elem_classes=["csv-download-btn"],
                            )

                    chatbot = gr.Chatbot(
                        elem_id="conv-chat",
                        show_label=False,
                        buttons=[],
                        feedback_options=("Like", "Dislike"),
                        # Message de bienvenue : affiché tant que la discussion est vide
                        placeholder=_welcome_banner_html(),
                    )
                    with gr.Row(elem_id="feedback-box-row", visible=False) as feedback_box:
                        feedback_input = gr.Textbox(
                            placeholder="Expliquez ce qui ne va pas pour relancer une génération corrigée...",
                            show_label=False,
                            container=False,
                            scale=8,
                        )
                        feedback_send_btn = gr.Button("Corriger", elem_classes=["feedback-btn"], scale=1)
                        feedback_cancel_btn = gr.Button("✕", elem_classes=["cancel-btn"], scale=0)
                    with gr.Row(elem_id="conv-input-row"):
                        chat_input = gr.Textbox(
                            placeholder="Posez votre question sur les enseignements...",
                            show_label=False,
                            container=False,
                            scale=9
                        )
                        send_btn = gr.Button("↑", elem_classes=["send-btn"], scale=0)

            # --- Page de Documentation Utilisateur ---
            with gr.Column(visible=False, elem_classes=["doc-card"]) as doc_page:
                gr.Markdown(load_markdown("documentation_utilisateur.md"))
                btn_back_doc = gr.Button("Retour")

        # Pied de page (Footer)
        with gr.Column(elem_classes=["footer"]):
            footer_logo = f'<a href="#" style="text-decoration: none;" onclick="document.getElementById(\'btn-go-home\').click(); return false;"><img src="data:image/png;base64,{b64_logo}" style="height: 48px; margin-right: 4rem;" /></a>' if b64_logo else ""
                
            with gr.Row():
                gr.HTML(f"""
                <div style="display: flex; align-items: flex-start; padding-left: 2rem; gap: 4rem;">
                    <div>{footer_logo}</div>
                    <div style="line-height: 1.8; color: #1f2937;">
                        <strong>Aide</strong><br>
                        <a href="#" onclick="document.getElementById('btn-show-doc').click(); return false;">Documentation</a>
                    </div>
                    <div style="line-height: 1.8; color: #1f2937;">
                        <strong>Légal</strong><br>
                        <a href="#" onclick="document.getElementById('btn-show-mentions').click(); return false;">Mentions légales</a><br>
                        <a href="#" onclick="document.getElementById('btn-show-privacy').click(); return false;">Politique de confidentialité</a><br>
                        <a href="#" onclick="document.getElementById('btn-show-cgu').click(); return false;">Conditions générales d'utilisation</a><br>
                        <a href="#" onclick="document.getElementById('btn-show-registry').click(); return false;">Registre des traitements (Art. 30)</a>
                    </div>
                </div>
                """, scale=3)
                system_status_box = gr.HTML("", scale=1)
            
            # Boutons invisibles pour déclencher l'affichage des pages depuis le footer HTML
            btn_go_home = gr.Button(elem_id="btn-go-home", elem_classes=["hidden-btn"])
            btn_show_doc = gr.Button(elem_id="btn-show-doc", elem_classes=["hidden-btn"])
            btn_show_mentions = gr.Button(elem_id="btn-show-mentions", elem_classes=["hidden-btn"])
            btn_show_privacy = gr.Button(elem_id="btn-show-privacy", elem_classes=["hidden-btn"])
            btn_show_cgu = gr.Button(elem_id="btn-show-cgu", elem_classes=["hidden-btn"])
            btn_show_registry = gr.Button(elem_id="btn-show-registry", elem_classes=["hidden-btn"])
            # Canal caché : le JavaScript y écrit une action sur une discussion (sélection,
            # renommage, suppression, ouverture depuis le profil) puis clique sur le bouton caché.
            # Il est dans le pied de page, toujours présent : Gradio retire du DOM les pages masquées.
            conv_action_input = gr.Textbox(elem_id="conv-action-input", elem_classes=["hidden-btn"], show_label=False, container=False)
            conv_action_btn = gr.Button(elem_id="conv-action-btn", elem_classes=["hidden-btn"])

        status_timer = gr.Timer(30)
        status_timer.tick(_status_badges_html, outputs=[system_status_box], show_progress="hidden", api_name=False)
        demo.load(_status_badges_html, outputs=[system_status_box], show_progress="hidden", api_name=False)

        # --- Callbacks ---

        def go_to_page(page_name, session):
            s_in = s_up = prof = leg_m = leg_p = leg_c = leg_r = doc = conv = gr.update(visible=False)
            if page_name == "mentions": leg_m = gr.update(visible=True)
            elif page_name == "privacy": leg_p = gr.update(visible=True)
            elif page_name == "cgu": leg_c = gr.update(visible=True)
            elif page_name == "registry": leg_r = gr.update(visible=True)
            elif page_name == "doc": doc = gr.update(visible=True)
            elif page_name == "home":
                if session is None: s_in = gr.update(visible=True)
                else: conv = gr.update(visible=True)
            elif page_name == "profile":
                if session is not None: prof = gr.update(visible=True)
            return s_in, s_up, prof, leg_m, leg_p, leg_c, leg_r, doc, conv

        page_outputs = [signin_page, signup_page, profile_page, legal_mentions_page, legal_privacy_page, legal_cgu_page, legal_registry_page, doc_page, conversation_page]
        
        btn_go_home.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_show_doc.click(lambda s: go_to_page("doc", s), inputs=[session_user], outputs=page_outputs)
        btn_show_mentions.click(lambda s: go_to_page("mentions", s), inputs=[session_user], outputs=page_outputs)
        btn_show_privacy.click(lambda s: go_to_page("privacy", s), inputs=[session_user], outputs=page_outputs)
        btn_show_cgu.click(lambda s: go_to_page("cgu", s), inputs=[session_user], outputs=page_outputs)
        btn_show_registry.click(lambda s: go_to_page("registry", s), inputs=[session_user], outputs=page_outputs)
        
        btn_back_1.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_2.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_3.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_4.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_doc.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_to_conv.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)

        _profile_card_md = _profile_card_html

        def do_sign_in(first_name, last_name, password, request: gr.Request = None):
            result = auth_service.login(first_name, last_name, password)
            if not result.ok:
                return (
                    gr.update(), gr.update(visible=True), gr.update(visible=False), gr.update(visible=False),
                    gr.update(visible=False), _status_html(result.message, ok=False), "", "",
                    [], _conv_list_html([]), None, "", gr.update(visible=False),
                    gr.update(), gr.update(value=None, interactive=False)
                )
            user = result.user
            gr.Info(result.message)
            _set_view(request, None)

            conversations = conv_storage.list_conversations(user.nom_util)

            header_user_name_str = _header_user_html(user)
            try:
                stats = conv_storage.get_user_activity_stats(user.nom_util)
            except Exception:
                stats = {}

            return (
                user, gr.update(visible=False), gr.update(visible=False), gr.update(visible=False),
                gr.update(visible=True), "", _profile_card_md(user, stats), "",
                gr.update(value=[], placeholder=_welcome_banner_html(user)), _conv_list_html(conversations), None,
                header_user_name_str, gr.update(visible=True),
                gr.update(value=_status_badges_html()), gr.update(value=None, interactive=False)
            )

        signin_button.click(
            do_sign_in,
            inputs=[signin_first_name, signin_last_name, signin_password],
            outputs=[
                session_user, signin_page, signup_page, profile_page, conversation_page,
                signin_status, profile_info, profile_status,
                chatbot, conv_list_html, current_conv_id, header_user_name, header_profile_container,
                system_status_box, csv_download_btn
            ]
        )

        def _profile_payload(user):
            """Contenu dynamique du profil : en-tête et activité récente."""
            try:
                stats = conv_storage.get_user_activity_stats(user.nom_util)
            except Exception:
                stats = {}
            try:
                recent = conv_storage.list_conversations(user.nom_util)
            except Exception:
                recent = []
            return _profile_card_html(user, stats), _profile_recent_html(recent)

        def go_to_profile_view(user):
            pages = go_to_page("profile", user)
            if user is None:
                return (*pages, *(gr.update() for _ in range(7)))
            card_html, recent_html = _profile_payload(user)
            return (
                *pages,
                card_html, user.prenom, user.nom, recent_html, "",
                gr.update(visible=False), gr.update(visible=True),
            )

        go_to_profile_btn.click(
            go_to_profile_view,
            inputs=[session_user],
            outputs=page_outputs + [
                profile_info, edit_first_name, edit_last_name, profile_recent, profile_status,
                clear_history_confirm, btn_start_clear_history,
            ],
        )

        def do_sign_up(first_name, last_name, password, confirm, rgpd_consent):
            result = auth_service.register(password, confirm, first_name, last_name, rgpd_consent=rgpd_consent)
            if not result.ok:
                return (
                    gr.update(visible=True),
                    gr.update(visible=False),
                    _status_html(result.message, ok=False),
                    "",
                )
            return (
                gr.update(visible=False),
                gr.update(visible=True),
                "",
                _status_html(result.message, ok=True),
            )

        signup_button.click(
            do_sign_up,
            inputs=[
                signup_first_name,
                signup_last_name,
                signup_password,
                signup_confirm,
                signup_rgpd,
            ],
            outputs=[signup_page, signin_page, signup_status, signin_status],
        )

        def show_signup():
            return gr.update(visible=False), gr.update(visible=True), "", False

        def show_signin():
            return gr.update(visible=False), gr.update(visible=True), ""

        go_to_signup.click(show_signup, outputs=[signin_page, signup_page, signup_status, signup_rgpd])
        go_to_signin.click(show_signin, outputs=[signup_page, signin_page, signin_status])

        def do_disconnect(request: gr.Request = None):
            _forget_view(request)
            return (
                None, gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), "", "", "",
                "",
                gr.update(value=[], placeholder=_welcome_banner_html()), _conv_list_html([]), None, "", gr.update(visible=False),
                gr.update(value=_status_badges_html()), gr.update(value=None, interactive=False)
            )

        disconnect_button.click(
            do_disconnect,
            outputs=[
                session_user, signin_page, profile_page, conversation_page, signin_first_name, signin_last_name, signin_password,
                profile_status,
                chatbot, conv_list_html, current_conv_id, header_user_name, header_profile_container,
                system_status_box, csv_download_btn
            ]
        )

        def cancel_edit(user):
            """Remet les champs aux valeurs actuelles du compte."""
            if user is None:
                return gr.update(), gr.update(), ""
            return user.prenom, user.nom, ""

        cancel_profile_button.click(
            cancel_edit,
            inputs=[session_user],
            outputs=[edit_first_name, edit_last_name, profile_status],
        )

        def do_save_profile(user, first_name, last_name):
            if user is None:
                return user, _status_html("Session expirée, merci de vous reconnecter.", ok=False), gr.update(), gr.update(), gr.update(), gr.update()
            result = auth_service.update_profile(user, first_name, last_name)
            if not result.ok:
                return user, _status_html(result.message, ok=False), gr.update(), gr.update(), gr.update(), gr.update()
            updated_user = result.user or user
            gr.Info(result.message)
            try:
                stats = conv_storage.get_user_activity_stats(updated_user.nom_util)
            except Exception:
                stats = {}
            return (
                updated_user, _status_html(result.message, ok=True), _profile_card_html(updated_user, stats),
                _header_user_html(updated_user), updated_user.prenom, updated_user.nom,
            )

        save_profile_button.click(
            do_save_profile,
            inputs=[session_user, edit_first_name, edit_last_name],
            outputs=[session_user, profile_status, profile_info, header_user_name, edit_first_name, edit_last_name],
        )

        # --- Effacer l'historique (le compte est conservé) ---
        btn_start_clear_history.click(
            lambda: (gr.update(visible=True), gr.update(visible=False)),
            outputs=[clear_history_confirm, btn_start_clear_history],
        )
        btn_cancel_clear_history.click(
            lambda: (gr.update(visible=False), gr.update(visible=True)),
            outputs=[clear_history_confirm, btn_start_clear_history],
        )

        def do_clear_history(user, request: gr.Request = None):
            if user is None:
                gr.Warning("Session expirée, veuillez vous reconnecter.")
                return tuple(gr.update() for _ in range(8))
            conv_storage.delete_all_conversations(user.nom_util)
            _set_view(request, None)
            gr.Info("Votre historique de discussions a été effacé.")
            card_html, recent_html = _profile_payload(user)
            return (
                card_html, recent_html,
                [], None, _conv_list_html([]), gr.update(value=None, interactive=False),
                gr.update(visible=False), gr.update(visible=True),
            )

        btn_confirm_clear_history.click(
            do_clear_history,
            inputs=[session_user],
            outputs=[
                profile_info, profile_recent,
                chatbot, current_conv_id, conv_list_html, csv_download_btn,
                clear_history_confirm, btn_start_clear_history,
            ],
        )

        # --- Secure Password Change (R2) ---
        def do_change_password(user, current_p, new_p, confirm_p):
            if user is None:
                gr.Warning("Session expirée, veuillez vous reconnecter.")
                return user, gr.update(), gr.update(), gr.update()
            result = auth_service.change_password(user, current_p, new_p, confirm_p)
            if not result.ok:
                gr.Warning(result.message)
                return user, gr.update(), gr.update(), gr.update()
            gr.Info(result.message)
            updated_user = result.user or user
            return updated_user, "", "", ""

        btn_submit_pwd.click(
            do_change_password,
            inputs=[session_user, current_pwd_input, new_pwd_input, confirm_pwd_input],
            outputs=[session_user, current_pwd_input, new_pwd_input, confirm_pwd_input],
        )

        # --- GDPR Account Deletion (R6) ---
        btn_start_delete_account.click(
            lambda: (gr.update(visible=True), gr.update(visible=False), ""),
            outputs=[delete_confirm_section, btn_start_delete_account, delete_password_input],
        )
        btn_cancel_delete_account.click(
            lambda: (gr.update(visible=False), gr.update(visible=True), ""),
            outputs=[delete_confirm_section, btn_start_delete_account, delete_password_input],
        )

        def do_delete_account(user, password, request: gr.Request = None):
            if user is None:
                gr.Warning("Session expirée ou invalide.")
                return (
                    user, gr.update(), gr.update(), gr.update(),
                    gr.update(), gr.update(), "",
                    gr.update(), gr.update(), gr.update(),
                    gr.update(), gr.update()
                )
            result = auth_service.delete_account(user, password)
            if not result.ok:
                gr.Warning(result.message)
                return (
                    user, gr.update(), gr.update(), gr.update(),
                    gr.update(visible=True), gr.update(visible=False), "",
                    gr.update(), gr.update(), gr.update(),
                    gr.update(), gr.update()
                )
            gr.Info("Votre compte et toutes vos données ont été définitivement supprimés.")
            _forget_view(request)
            return (
                None, gr.update(visible=True), gr.update(visible=False), gr.update(visible=False),
                gr.update(visible=False), gr.update(visible=True), "",
                gr.update(value=[], placeholder=_welcome_banner_html()), _conv_list_html([]), None,
                "", gr.update(visible=False)
            )

        btn_confirm_delete_account.click(
            do_delete_account,
            inputs=[session_user, delete_password_input],
            outputs=[
                session_user, signin_page, profile_page, conversation_page,
                delete_confirm_section, btn_start_delete_account, delete_password_input,
                chatbot, conv_list_html, current_conv_id,
                header_user_name, header_profile_container
            ],
        )
        # -------------------- Conversation: Core Chat Logic -------------------

        def _owned_conversations(user):
            return conv_storage.list_conversations(user.nom_util) if user else []

        def add_user_msg(message, history):
            """Étape 1 : affiche la question et l'indicateur « réponse en cours »."""
            if not message or not message.strip():
                return gr.update(), gr.update()
            if history and _is_typing(history[-1]):
                raise gr.Error("Une réponse est déjà en cours de génération dans cette discussion. Patientez avant d'envoyer une nouvelle question.")
            return (
                gr.update(value="", interactive=False),
                history + [{"role": "user", "content": message}, {"role": "assistant", "content": TYPING_HTML}],
            )

        async def bot_respond(user, history, current_cid, request: gr.Request = None):
            """Étape 2 : génère la réponse, l'enregistre et met à jour l'historique.

            Si l'utilisateur a changé de discussion entre-temps, la réponse est
            enregistrée dans sa conversation mais la discussion affichée n'est pas touchée.
            """
            if not user or not history:
                yield gr.update(), gr.update(), gr.update(), gr.update(), gr.update()
                return
            last_role = history[-1].get("role") if isinstance(history[-1], dict) else None
            if not _is_typing(history[-1]) and last_role != "user":
                yield gr.update(), gr.update(), gr.update(), gr.update(), gr.update()
                return

            base = history[:-1] if _is_typing(history[-1]) else list(history)
            try:
                async for update in _respond(user, base, current_cid, request):
                    yield update
            except Exception as e:
                # Filet de sécurité : l'indicateur de chargement ne doit jamais rester bloqué.
                logger.exception("Erreur inattendue dans bot_respond (conv=%s)", current_cid)
                _view(request)["pending"].discard(current_cid)
                yield (
                    base + [{"role": "assistant", "content": _format_error_msg(str(e))}],
                    gr.update(),
                    gr.update(),
                    gr.update(),
                    gr.update(interactive=True),
                )

        async def _respond(user, base, current_cid, request):
            user_msg = _message_text(base[-1]["content"])
            view = _view(request)
            token = view["token"]
            ollama_offline_exc: Optional[OllamaConnectionError] = None
            previous_messages: list = []  # messages de la discussion avant cette question

            if current_cid is None:
                # La discussion apparaît dans l'historique dès le premier message,
                # avec un titre provisoire remplacé ensuite par le titre de l'IA.
                provisional = user_msg[:40] + ("..." if len(user_msg) > 40 else "")
                conv = await asyncio.to_thread(conv_storage.create_conversation, user.nom_util, provisional)
                cid = conv.id
                if view["token"] == token:
                    view["cid"] = cid
                view["pending"].add(cid)
                await asyncio.to_thread(conv_storage.add_message, cid, "user", user_msg)
                conversations = await asyncio.to_thread(_owned_conversations, user)
                usage = await asyncio.to_thread(conv_storage.get_conversation_usage, cid)
                yield (
                    gr.update(),
                    cid if view["cid"] == cid else gr.update(),
                    _conv_list_html(conversations, view["cid"], usage),
                    gr.update(),
                    gr.update(),
                )
                try:
                    title = await LLMClient().generate_title(user_msg)
                    if title and title.strip():
                        await asyncio.to_thread(conv_storage.rename_conversation, cid, title)
                        conversations = await asyncio.to_thread(_owned_conversations, user)
                        yield gr.update(), gr.update(), _conv_list_html(conversations, view["cid"], usage), gr.update(), gr.update()
                except OllamaConnectionError as exc:
                    ollama_offline_exc = exc
                except Exception:
                    pass  # Le titre provisoire reste en place.
            else:
                cid = current_cid
                view["pending"].add(cid)
                previous_messages = list(await asyncio.to_thread(conv_storage.get_messages, cid))
                await asyncio.to_thread(conv_storage.add_message, cid, "user", user_msg)

            csv_file = None

            def show_stage(label):
                """Écran de chargement avec l'étape en cours (seulement si on regarde cette discussion)."""
                if not (view["token"] == token or view["cid"] == cid):
                    return gr.update(), gr.update(), gr.update(), gr.update(), gr.update()
                typing = {"role": "assistant", "content": _typing_html(label)}
                return base + [typing], gr.update(), gr.update(), gr.update(), gr.update()

            try:
                if ollama_offline_exc is not None:
                    raise ollama_offline_exc
                is_correction = user_msg.startswith("[Correction demandée] :")
                last_user, last_assistant = (None, None)
                sql_check = None  # contrôle A/B : seulement pour une question normale
                metrics = None
                box: list = []
                fixes_previous_sql = False
                if is_correction:
                    feedback_text = user_msg.replace("[Correction demandée] :", "").strip()
                    last_user, last_assistant = await asyncio.to_thread(conv_storage.get_last_exchange, cid)
                    fixes_previous_sql = bool(last_user and last_assistant and last_assistant.sql_generated)

                # Replace la question dans la discussion. Pour une correction, c'est la question
                # corrigée qui est complétée, avec les seuls échanges qui la précèdent.
                question, context_messages = user_msg, previous_messages
                if fixes_previous_sql:
                    question = last_user.content
                    context_messages = list(
                        itertools.takewhile(lambda m: m.id != last_user.id, previous_messages)
                    )
                context_box: list = []
                async for update in _run_with_stages(
                    contextualize_question(question, _conversation_turns(context_messages)),
                    context_box,
                    show_stage,
                ):
                    yield update
                question = context_box[0].question

                if is_correction:
                    if fixes_previous_sql:
                        async for update in _run_with_stages(
                            ask_database_correction_with_metrics(
                                question=question,
                                previous_sql=last_assistant.sql_generated,
                                feedback=feedback_text,
                            ),
                            box,
                            show_stage,
                        ):
                            yield update
                        query_result = box[0]
                        sql_str, results = query_result.sql, query_result.rows
                        metrics = query_result.metrics
                    else:
                        async for update in _run_with_stages(ask_database_checked(question), box, show_stage):
                            yield update
                        sql_check = box[0]
                        sql_str, results = sql_check.sql, sql_check.rows
                        metrics = sql_check.metrics
                else:
                    # Deux requêtes indépendantes (A : structure seule, B : avec valeurs réelles),
                    # comparaison des résultats, arbitrage si désaccord. Lecture seule stricte.
                    async for update in _run_with_stages(ask_database_checked(question), box, show_stage):
                        yield update
                    sql_check = box[0]
                    sql_str, results = sql_check.sql, sql_check.rows
                    metrics = sql_check.metrics
                metrics = add_generation_metrics(metrics, context_box[0].usage)

                verification = None
                summary = None
                off_topic = sql_check is not None and sql_check.status == SQL_CHECK_OFF_TOPIC
                try:
                    # Synthèse puis vérification de sa cohérence avec les données brutes.
                    eval_question = (
                        f"{question} (précision: {feedback_text})"
                        if fixes_previous_sql
                        else question
                    )
                    answer_box: list = []
                    if not off_topic:  # rien à résumer ni à vérifier
                        async for update in _run_with_stages(
                            summarize_and_verify(eval_question, results, LLMClient()), answer_box, show_stage
                        ):
                            yield update
                        answer = answer_box[0]
                        summary, verification = answer.summary, answer
                except Exception:
                    # Preserve useful data even if the second Ollama call fails.
                    summary = "Les résultats sont disponibles ci-dessous, mais la synthèse est temporairement indisponible."
                # Le SQL est toujours inclus : le mode « Sans SQL » le masque à l'affichage.
                bot_md = _format_bot_response(
                    sql_str,
                    results,
                    summary=summary,
                    verification=verification,
                    sql_check=sql_check,
                    metrics=metrics,
                )
                await asyncio.to_thread(
                    conv_storage.add_message,
                    cid,
                    "assistant",
                    bot_md,
                    sql_str or None,
                    duration_ms=metrics.total_duration_ms if metrics else None,
                    llm_duration_ms=metrics.llm_duration_ms if metrics else None,
                    sql_duration_ms=metrics.sql_duration_ms if metrics else None,
                    prompt_tokens=metrics.prompt_tokens if metrics and metrics.tokens_available else None,
                    completion_tokens=metrics.completion_tokens if metrics and metrics.tokens_available else None,
                    total_tokens=metrics.total_tokens if metrics and metrics.tokens_available else None,
                )
                if not has_no_data(results):
                    csv_file = create_results_csv(results)
            except OffTopicError:  # demande de correction sans rapport avec la base
                bot_md = OFF_TOPIC_MESSAGE
                await asyncio.to_thread(conv_storage.add_message, cid, "assistant", bot_md)
            except OllamaConnectionError as e:
                logger.warning("Serveur IA indisponible (conv=%s) : %s", cid, e)
                bot_md = _format_error_msg("Le serveur IA est actuellement indisponible.")
                await asyncio.to_thread(conv_storage.add_message, cid, "assistant", bot_md)
            except Exception as e:
                logger.exception("Erreur lors de la génération de la réponse (conv=%s)", cid)
                bot_md = _format_error_msg(str(e))
                await asyncio.to_thread(conv_storage.add_message, cid, "assistant", bot_md)
            finally:
                view["pending"].discard(cid)

            conversations = await asyncio.to_thread(_owned_conversations, user)
            # Mise à jour de l'écran si l'utilisateur n'a pas changé de discussion
            # depuis l'envoi, ou s'il est revenu sur celle-ci entre-temps.
            still_here = view["token"] == token or view["cid"] == cid
            display_cid = cid if still_here else view["cid"]
            usage = (
                await asyncio.to_thread(conv_storage.get_conversation_usage, display_cid)
                if display_cid is not None
                else None
            )
            list_html = _conv_list_html(conversations, display_cid, usage)

            if not still_here:
                # L'utilisateur regarde une autre discussion : on ne l'écrase pas.
                yield gr.update(), gr.update(), list_html, gr.update(), gr.update()
                return

            csv_btn_update = gr.update(value=csv_file, interactive=True) if csv_file else gr.update(value=None, interactive=False)
            yield (
                base + [{"role": "assistant", "content": bot_md}],
                cid,
                list_html,
                csv_btn_update,
                gr.update(interactive=True),
            )

        # Plusieurs réponses peuvent être générées en parallèle (autres discussions,
        # autres utilisateurs) : pas de file d'attente unique ni d'envoi ignoré.
        for trigger in (chat_input.submit, send_btn.click):
            trigger(
                add_user_msg,
                inputs=[chat_input, chatbot],
                outputs=[chat_input, chatbot],
                show_progress="hidden",
                trigger_mode="multiple",
                concurrency_limit=None,
            ).success(
                bot_respond,
                inputs=[session_user, chatbot, current_conv_id],
                outputs=[chatbot, current_conv_id, conv_list_html, csv_download_btn, chat_input],
                show_progress="hidden",
                # Sans « multiple », Gradio ignore la réponse demandée si une autre
                # réponse est encore en cours (cause du bug « + » puis envoi).
                trigger_mode="multiple",
                concurrency_limit=None,
            )

        def on_chatbot_feedback(like_data: gr.LikeData, current_cid):
            val_text = _message_text(getattr(like_data, "value", ""))
            if "nsql-error-msg" in val_text or "**Erreur :**" in val_text:
                return gr.update(visible=False), gr.update(value="")
            is_liked = like_data.liked is True or like_data.liked == "Like"
            if current_cid is not None:
                rating = 1 if is_liked else -1
                conv_storage.add_feedback(conversation_id=current_cid, rating=rating)
            if is_liked:
                if current_cid is not None and _learn_from_liked_correction(
                    conv_storage, current_cid, getattr(like_data, "index", None)
                ):
                    gr.Info("Merci ! Votre correction sera prise en compte pour les prochaines questions.")
                else:
                    gr.Info("Merci pour votre retour !")
                return gr.update(visible=False), gr.update(value="")
            else:
                gr.Info("Précisez l'erreur dans l'encadré ci-dessous pour relancer une génération corrigée.")
                return gr.update(visible=True), gr.update(value="")

        chatbot.like(
            on_chatbot_feedback,
            inputs=[current_conv_id],
            outputs=[feedback_box, feedback_input],
            show_progress="hidden",
        )

        def add_feedback_msg(feedback_text, history, current_cid, request: gr.Request = None):
            if not feedback_text or not feedback_text.strip():
                raise gr.Error("Le message de correction ne peut pas être vide.")
            view = _view(request)
            if current_cid is not None and current_cid in view["pending"]:
                raise gr.Error("Une réponse est déjà en cours de génération dans cette discussion.")
            if current_cid is not None:
                conv_storage.add_feedback(
                    conversation_id=current_cid,
                    rating=-1,
                    comment=feedback_text.strip(),
                )
            formatted_msg = f"[Correction demandée] : {feedback_text.strip()}"
            return (
                gr.update(visible=False),
                gr.update(value=""),
                history + [{"role": "user", "content": formatted_msg}, {"role": "assistant", "content": TYPING_HTML}],
            )

        def cancel_feedback():
            return gr.update(visible=False), gr.update(value="")

        feedback_cancel_btn.click(
            cancel_feedback,
            outputs=[feedback_box, feedback_input],
            show_progress="hidden",
        )

        for trigger in (feedback_input.submit, feedback_send_btn.click):
            trigger(
                add_feedback_msg,
                inputs=[feedback_input, chatbot, current_conv_id],
                outputs=[feedback_box, feedback_input, chatbot],
                show_progress="hidden",
                trigger_mode="multiple",
                concurrency_limit=None,
            ).success(
                bot_respond,
                inputs=[session_user, chatbot, current_conv_id],
                outputs=[chatbot, current_conv_id, conv_list_html, csv_download_btn, chat_input],
                show_progress="hidden",
                trigger_mode="multiple",
                concurrency_limit=None,
            )

        def do_new_conversation(user, request: gr.Request = None):
            _set_view(request, None)
            return [], None, _conv_list_html(_owned_conversations(user)), gr.update(value=None, interactive=False), gr.update(visible=False), gr.update(interactive=True)

        new_chat_btn.click(
            do_new_conversation,
            inputs=[session_user],
            outputs=[chatbot, current_conv_id, conv_list_html, csv_download_btn, feedback_box, chat_input],
            show_progress="hidden",
        )

        def do_conv_action(action_json, user, current_cid, request: gr.Request = None):
            """Sélection, renommage ou suppression d'une discussion depuis l'historique."""
            no_change = (gr.update(), gr.update(), gr.update(), gr.update(), gr.update())
            if not user or not action_json:
                return no_change
            try:
                payload = json.loads(action_json)
                action = payload.get("action")
                cid = int(payload.get("cid"))
            except (ValueError, TypeError, AttributeError):
                return no_change

            # Seules les discussions de l'utilisateur connecté sont modifiables.
            conversations = _owned_conversations(user)
            if cid not in {c.id for c in conversations}:
                gr.Warning("Discussion introuvable.")
                usage = (
                    conv_storage.get_conversation_usage(current_cid)
                    if current_cid is not None
                    else None
                )
                return gr.update(), gr.update(), _conv_list_html(conversations, current_cid, usage), gr.update(), gr.update()

            if action == "select":
                _set_view(request, cid)
                history = _history_from_messages(conv_storage.get_messages(cid))
                usage = conv_storage.get_conversation_usage(cid)
                is_pending = cid in _view(request)["pending"]
                if is_pending:
                    history.append({"role": "assistant", "content": TYPING_HTML})
                return history, cid, _conv_list_html(conversations, cid, usage), gr.update(value=None, interactive=False), gr.update(interactive=not is_pending)

            if action == "rename":
                title = str(payload.get("title") or "").strip()
                if title and conv_storage.rename_conversation(cid, title):
                    gr.Info("Discussion renommée.")
                usage = (
                    conv_storage.get_conversation_usage(current_cid)
                    if current_cid is not None
                    else None
                )
                return gr.update(), gr.update(), _conv_list_html(_owned_conversations(user), current_cid, usage), gr.update(), gr.update()

            if action == "delete":
                conv_storage.delete_conversation(cid)
                gr.Info("Discussion supprimée.")
                remaining = _owned_conversations(user)
                if cid == current_cid:
                    _set_view(request, None)
                    return [], None, _conv_list_html(remaining), gr.update(value=None, interactive=False), gr.update(interactive=True)
                usage = (
                    conv_storage.get_conversation_usage(current_cid)
                    if current_cid is not None
                    else None
                )
                return gr.update(), gr.update(), _conv_list_html(remaining, current_cid, usage), gr.update(), gr.update()

            return no_change

        conv_action_btn.click(
            do_conv_action,
            inputs=[conv_action_input, session_user, current_conv_id],
            outputs=[chatbot, current_conv_id, conv_list_html, csv_download_btn, chat_input],
            show_progress="hidden",
        )

        def open_chat_from_profile(action_json, user):
            """Clic dans « Activité récente » : on affiche la page de discussion (le chargement
            de la discussion est fait par do_conv_action, sur le même clic)."""
            try:
                payload = json.loads(action_json or "{}")
            except ValueError:
                payload = {}
            if user is None or not payload.get("open"):
                return tuple(gr.update() for _ in page_outputs)
            return go_to_page("home", user)

        conv_action_btn.click(
            open_chat_from_profile,
            inputs=[conv_action_input, session_user],
            outputs=page_outputs,
            show_progress="hidden",
        )

        # Bascule Avec SQL / Sans SQL : uniquement côté navigateur (voir toggle_sql_js).
        view_mode.change(None, inputs=[view_mode], outputs=None, js=toggle_sql_js)

        # Bouton « Conversations » : ouvre/ferme le panneau (JS) et affiche la page de discussion.
        conversations_btn.click(None, js=toggle_sidebar_js)
        conversations_btn.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs, show_progress="hidden")

        demo.unload(_forget_view)

    return demo

if __name__ == "__main__":
    configure_logging()
    build_app().launch(server_name="0.0.0.0", server_port=7860, share=True, theme=theme, css=custom_css, js=force_light_mode_js)
