"""Gradio application entry point."""

from __future__ import annotations
import os
import base64
import re
import time
import gradio as gr
from .service.auth import AuthService
from .storage.conversations import ConversationStorage, ConversationUsage, Message
from .service.core import QueryMetrics, ask_database_with_metrics

def load_markdown(filename: str) -> str:
    candidates = [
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
logo_path = os.path.join(os.path.dirname(__file__), "logo.png")
try:
    with open(logo_path, "rb") as f:
        b64_logo = base64.b64encode(f.read()).decode("utf-8")
    logo_html = f'<div style="display: flex; align-items: center; gap: 10px;"><img src="data:image/png;base64,{b64_logo}" style="height: 32px;" /> <h2 style="margin:0; font-weight:600; color:black;">NaturSQL</h2></div>'
except Exception:
    b64_logo = ""
    logo_html = '<h2 style="margin:0; font-weight:600; color:black;">NaturSQL</h2>'

# Script to remove dark mode forcefully from Gradio
force_light_mode_js = """
function() {
    document.body.classList.remove('dark');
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
    background: white;
    padding-top: 2.5rem !important;
    padding-bottom: 1.5rem !important;
    padding-left: 2rem;
    padding-right: 2rem;
    border-bottom: 1px solid #e5e7eb;
    width: 100vw;
    margin-left: calc(-50vw + 50%) !important;
    margin-top: -1rem !important;
    box-sizing: border-box;
    margin-bottom: 0 !important;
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
    background: white;
    padding: 2.5rem;
    border-radius: 0.5rem;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.05);
    margin: 3rem auto 0 auto;
    max-width: 500px;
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

/* --- Conversation Page CSS --- */
#conv-page {
    display: flex;
    flex-direction: row;
    width: 100vw;
    margin-left: calc(-50vw + 50%) !important;
    height: calc(100vh - 132px); /* Fill space without grey band */
    background: #f8f9fa;
    border-top: 1px solid #e5e7eb;
}
#conv-sidebar {
    width: 260px;
    background: #fafafa;
    border-right: 1px solid #e5e7eb;
    display: flex;
    flex-direction: column;
    padding: 16px;
    height: 100%;
}
#conv-main {
    flex-grow: 1;
    display: flex;
    flex-direction: column;
    background: white;
    padding: 24px;
    height: 100%;
}
#conv-chat {
    flex-grow: 1;
    overflow-y: auto;
    margin-bottom: 16px;
}
.sidebar-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-weight: 600;
    margin-bottom: 16px;
}
.new-chat-btn {
    background: none !important;
    border: none !important;
    font-size: 24px !important;
    cursor: pointer;
    box-shadow: none !important;
    padding: 0 4px !important;
    min-width: 0 !important;
    line-height: 1 !important;
    color: #374151 !important;
}
.new-chat-btn:hover {
    color: #000000 !important;
}
.search-bar {
    margin-bottom: 16px;
}
.search-bar input {
    border-radius: 20px !important;
    background: #ffffff !important;
    border: 1px solid #e5e7eb !important;
}
.chat-list-title {
    font-size: 12px;
    color: #6b7280;
    margin-bottom: 8px;
    padding-left: 4px;
}
.chat-list {
    flex-grow: 1;
    overflow-y: auto;
    background: transparent !important;
    border: none !important;
}
.chat-list .wrap {
    display: flex !important;
    flex-direction: column !important;
    gap: 2px !important;
    border: none !important;
    background: transparent !important;
    box-shadow: none !important;
}
.chat-list label {
    display: block !important;
    padding: 10px 12px !important;
    cursor: pointer !important;
    border-radius: 8px !important;
    border: none !important;
    background: transparent !important;
    margin-bottom: 2px !important;
    box-shadow: none !important;
    width: 100% !important;
    box-sizing: border-box !important;
}
.chat-list label:hover {
    background: #e5e7eb !important;
}
.chat-list label.selected {
    background: #e5e7eb !important;
    font-weight: 600 !important;
}
.chat-list input[type="radio"] {
    display: none !important;
}
.chat-list input[type="radio"] + span::before {
    display: none !important; /* Hide radio circle */
}
.chat-list span {
    margin-left: 0 !important;
    display: block !important;
    white-space: nowrap !important;
    overflow: hidden !important;
    text-overflow: ellipsis !important;
    font-size: 13px !important;
    color: #374151 !important;
}
.user-info-sidebar {
    margin-top: auto;
    padding-top: 16px;
    border-top: 1px solid #e5e7eb;
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 14px;
    font-weight: 500;
}
.user-info-sidebar img {
    border-radius: 50%;
    width: 24px;
    height: 24px;
}
.profile-link-btn {
    background: none !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
    color: inherit !important;
    min-width: 0 !important;
    text-align: left !important;
}
#conv-metrics-bar {
    background: #f9fafb;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 10px 14px;
    margin-bottom: 12px;
}
.conv-metrics-content {
    display: flex;
    flex-wrap: wrap;
    gap: 16px;
    align-items: center;
    font-size: 13px;
    color: #374151;
}
.conv-metrics-content strong {
    color: #111827;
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


def _format_duration_ms(duration_ms: float | None) -> str:
    if duration_ms is None:
        return "indisponible"
    if duration_ms < 1000.0:
        return f"{round(duration_ms)} ms"
    return f"{duration_ms / 1000.0:.2f} s"


def _format_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _format_query_metrics_md(metrics: QueryMetrics) -> str:
    temps_str = _format_duration_ms(metrics.total_duration_ms)
    tokens_str = (
        _format_int(metrics.total_tokens) if metrics.tokens_available else "indisponible"
    )
    return f"---\n**Temps :** {temps_str} &nbsp;|&nbsp; **Tokens :** {tokens_str}"


def _format_stored_message_metrics_md(msg: Message) -> str:
    if (
        msg.duration_ms is None
        and msg.prompt_tokens is None
        and msg.completion_tokens is None
        and msg.total_tokens is None
    ):
        return ""
    tokens_available = (
        msg.prompt_tokens is not None
        or msg.completion_tokens is not None
        or msg.total_tokens is not None
    )
    prompt_tok = msg.prompt_tokens or 0
    comp_tok = msg.completion_tokens or 0
    total_tok = msg.total_tokens if msg.total_tokens is not None else (prompt_tok + comp_tok)
    temps_str = _format_duration_ms(msg.duration_ms)
    tokens_str = _format_int(total_tok) if tokens_available else "indisponible"
    return f"---\n**Temps :** {temps_str} &nbsp;|&nbsp; **Tokens :** {tokens_str}"


_LEGACY_METRICS_FOOTER_RE = re.compile(
    r"\n*---\n(?:⏱️\s*)?\*\*Temps :\*\*[^\n]*$"
)


def _format_history_message_content(msg: Message) -> str:
    """Normalize legacy metrics footers in reloaded assistant messages."""
    content = msg.content
    if msg.role != "assistant":
        return content

    stored_footer = _format_stored_message_metrics_md(msg)
    match = _LEGACY_METRICS_FOOTER_RE.search(content)
    if match:
        if stored_footer:
            return _LEGACY_METRICS_FOOTER_RE.sub(f"\n\n{stored_footer}", content)
        footer = match.group(0)
        footer = footer.replace("⏱️ ", "").replace("🔢 ", "")
        footer = re.sub(r"\s*\([^)]*\)", "", footer)
        return f"{content[:match.start()]}{footer}"

    if stored_footer and "**Temps :**" not in content:
        return f"{content}\n\n{stored_footer}"
    return content


def _format_conversation_usage_html(usage: ConversationUsage | None) -> str:
    if usage is None or (usage.request_count == 0 and usage.total_tokens == 0):
        return (
            '<div class="conv-metrics-content">'
            "<span>Discussion : <strong>0</strong> requête</span>"
            "<span>Tokens discussion : <strong>0</strong></span>"
            "<span>Temps moyen : <strong>0 ms</strong></span>"
            "</div>"
        )
    req_label = "requête" if usage.request_count <= 1 else "requêtes"
    return (
        '<div class="conv-metrics-content">'
        f"<span>Discussion : <strong>{usage.request_count}</strong> {req_label}</span>"
        f"<span>Tokens discussion : <strong>{_format_int(usage.total_tokens)}</strong></span>"
        f"<span>Temps moyen : <strong>{_format_duration_ms(usage.average_duration_ms)}</strong></span>"
        "</div>"
    )


def _format_bot_response(
    sql: str | None,
    results: list[dict] | None,
    metrics: QueryMetrics | None = None,
) -> str:
    if not sql and not results:
        base_msg = "Désolé, je n'ai pas pu comprendre la demande ou aucune donnée n'a été trouvée."
        if metrics is not None:
            return f"{base_msg}\n\n{_format_query_metrics_md(metrics)}"
        return base_msg

    md_parts = []
    if sql:
        lines = sql.strip().split("\n")
        code_lines = [f"{i+1:>3} │ {line}" for i, line in enumerate(lines)]
        md_parts.append(f"```sql\n{chr(10).join(code_lines)}\n```")

    if results:
        headers = list(results[0].keys())

        # Filtrer les colonnes completement vides
        active_headers = []
        for h in headers:
            if any(row.get(h) is not None and str(row.get(h)).strip() != "" for row in results):
                active_headers.append(h)

        if not active_headers:
            active_headers = headers

        display_headers = [h.replace("_", " ").title() for h in active_headers]

        if len(active_headers) == 1:
            # Affichage en liste à puces si une seule colonne
            md_parts.append(f"**{display_headers[0]} :**\n")
            for i, row in enumerate(results):
                if i >= 50:
                    md_parts.append(f"\n*... {len(results)-50} résultats supplémentaires masqués ...*")
                    break
                val = row.get(active_headers[0])
                val_str = str(val) if val is not None and str(val).strip() != "" else "-"
                md_parts.append(f"- {val_str}")
        else:
            # Affichage en tableau Markdown (doit être joint par des sauts de ligne simples)
            table_lines = []
            table_lines.append("| " + " | ".join(display_headers) + " |")
            table_lines.append("|" + "|".join(["---"] * len(active_headers)) + "|")
            for i, row in enumerate(results):
                if i >= 50:
                    table_lines.append(f"*... {len(results)-50} résultats supplémentaires masqués ...*")
                    break
                r_str = []
                for h in active_headers:
                    val = row.get(h)
                    if val is None or str(val).strip() == "" or str(val) == "None":
                        r_str.append("-")
                    else:
                        r_str.append(str(val).replace("|", "\\|"))  # Echapement des pipes
                table_lines.append("| " + " | ".join(r_str) + " |")
            md_parts.append("\n".join(table_lines))
    else:
        md_parts.append("\n*Aucun résultat trouvé.*")

    if metrics is not None:
        md_parts.append(_format_query_metrics_md(metrics))

    return "\n\n".join(md_parts)

def build_app():
    auth_service = AuthService()
    conv_storage = ConversationStorage()
    conv_storage.ensure_schema()

    with gr.Blocks(title="NaturSQL Profile") as demo:
        session_user = gr.State(None)
        current_conv_id = gr.State(None)
        conv_id_map = gr.State({})  # maps radio choices to DB IDs

        # En-tête (Header)
        with gr.Column(elem_classes=["header"]):
            gr.HTML(logo_html)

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
                    
                    signup_status = gr.HTML()
                    signup_button = gr.Button("S'inscrire", variant="primary")
                    
                    with gr.Row(elem_classes=["auth-links"]):
                        go_to_signin = gr.Button("Se connecter")

            # --- Page de Profil ---
            with gr.Column(visible=False, elem_classes=["profile-card"]) as profile_page:
                btn_back_to_conv = gr.Button("← Retour aux conversations", size="sm")
                with gr.Row():
                    gr.HTML('<img src="https://ui-avatars.com/api/?name=User&background=random" style="border-radius: 50%; width: 80px; height: 80px;" />')
                    profile_info = gr.Markdown("Chargement du profil...")
                
                profile_status = gr.HTML()
                
                with gr.Row():
                    edit_profile_button = gr.Button("Modifier le profil")
                    disconnect_button = gr.Button("Déconnexion", variant="stop")
                    save_profile_button = gr.Button("Enregistrer", visible=False, variant="primary")
                
                with gr.Column(visible=False) as profile_edit_form:
                    edit_first_name = gr.Textbox(label="Prénom *", placeholder="Jean")
                    edit_last_name = gr.Textbox(label="Nom *", placeholder="Dupont")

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

            # --- Page de Conversation ---
            with gr.Column(visible=False, elem_id="conv-page") as conversation_page:
                with gr.Column(elem_id="conv-sidebar"):
                    with gr.Row(elem_classes=["sidebar-header"]):
                        gr.HTML("<div style='flex-grow: 1; margin: 0; padding: 0;'>≡ NaturSQL</div>", scale=1)
                        new_chat_btn = gr.Button("+", elem_classes=["new-chat-btn"], scale=0, min_width=30)
                    
                    search_bar = gr.Textbox(placeholder="Search", show_label=False, container=False, elem_classes=["search-bar"])
                    gr.HTML('<div class="chat-list-title">Chats</div>')
                    
                    conv_radio = gr.Radio(choices=[], show_label=False, container=False, elem_classes=["chat-list"])
                    
                    with gr.Row(elem_classes=["user-info-sidebar"]):
                        sidebar_user_html = gr.HTML()
                        go_to_profile_btn = gr.Button("Profil", elem_classes=["profile-link-btn"])

                with gr.Column(elem_id="conv-main"):
                    conv_metrics_html = gr.HTML(
                        _format_conversation_usage_html(None),
                        elem_id="conv-metrics-bar",
                    )
                    chatbot = gr.Chatbot(
                        elem_id="conv-chat",
                        show_label=False,
                    )
                    with gr.Row(elem_id="conv-input-row"):
                        chat_input = gr.Textbox(
                            placeholder="What would you like to know?",
                            show_label=False,
                            container=False,
                            scale=9
                        )
                        send_btn = gr.Button("↑", min_width=50, scale=1)

            # --- Page de Documentation Utilisateur ---
            with gr.Column(visible=False, elem_classes=["doc-card"]) as doc_page:
                gr.Markdown(load_markdown("documentation_utilisateur.md"))
                btn_back_doc = gr.Button("Retour")

        # Pied de page (Footer)
        with gr.Column(elem_classes=["footer"]):
            footer_logo = f'<img src="data:image/png;base64,{b64_logo}" style="height: 48px; margin-right: 4rem;" />' if b64_logo else ""
                
            gr.HTML(f"""
            <div style='display: flex; align-items: flex-start; padding-left: 2rem; gap: 4rem;'>
                <div>
                    {footer_logo}
                </div>
                <div style='line-height: 1.8; color: #1f2937;'>
                    <strong>Aide</strong><br>
                    <a href="#" style="color: #1f2937; text-decoration: none;" onclick="document.getElementById('btn-show-doc').click(); return false;">Documentation</a>
                </div>
                <div style='line-height: 1.8; color: #1f2937;'>
                    <strong>Légal</strong><br>
                    <a href="#" style="color: #1f2937; text-decoration: none;" onclick="document.getElementById('btn-show-mentions').click(); return false;">Mentions légales</a><br>
                    <a href="#" style="color: #1f2937; text-decoration: none;" onclick="document.getElementById('btn-show-privacy').click(); return false;">Politique de confidentialité</a><br>
                    <a href="#" style="color: #1f2937; text-decoration: none;" onclick="document.getElementById('btn-show-cgu').click(); return false;">Conditions générales d'utilisation</a>
                </div>
            </div>
            """)
            
            # Boutons invisibles pour déclencher l'affichage des pages depuis le footer HTML
            btn_show_doc = gr.Button(elem_id="btn-show-doc", elem_classes=["hidden-btn"])
            btn_show_mentions = gr.Button(elem_id="btn-show-mentions", elem_classes=["hidden-btn"])
            btn_show_privacy = gr.Button(elem_id="btn-show-privacy", elem_classes=["hidden-btn"])
            btn_show_cgu = gr.Button(elem_id="btn-show-cgu", elem_classes=["hidden-btn"])

        # --- Callbacks ---

        def go_to_page(page_name, session):
            s_in = s_up = prof = leg_m = leg_p = leg_c = doc = conv = gr.update(visible=False)
            if page_name == "mentions": leg_m = gr.update(visible=True)
            elif page_name == "privacy": leg_p = gr.update(visible=True)
            elif page_name == "cgu": leg_c = gr.update(visible=True)
            elif page_name == "doc": doc = gr.update(visible=True)
            elif page_name == "home":
                if session is None: s_in = gr.update(visible=True)
                else: conv = gr.update(visible=True)
            elif page_name == "profile":
                if session is not None: prof = gr.update(visible=True)
            return s_in, s_up, prof, leg_m, leg_p, leg_c, doc, conv

        page_outputs = [signin_page, signup_page, profile_page, legal_mentions_page, legal_privacy_page, legal_cgu_page, doc_page, conversation_page]
        
        btn_show_doc.click(lambda s: go_to_page("doc", s), inputs=[session_user], outputs=page_outputs)
        btn_show_mentions.click(lambda s: go_to_page("mentions", s), inputs=[session_user], outputs=page_outputs)
        btn_show_privacy.click(lambda s: go_to_page("privacy", s), inputs=[session_user], outputs=page_outputs)
        btn_show_cgu.click(lambda s: go_to_page("cgu", s), inputs=[session_user], outputs=page_outputs)
        
        btn_back_1.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_2.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_3.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_doc.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)
        btn_back_to_conv.click(lambda s: go_to_page("home", s), inputs=[session_user], outputs=page_outputs)

        def _profile_card_md(user) -> str:
            if not user:
                return "Erreur de chargement"
            return f"**{user.full_name}**"

        def _build_conv_choices(conversations):
            choices = []
            conv_map = {}
            for c in conversations:
                label = c.title
                if label in conv_map:
                    label = f"{c.title} #{c.id}"
                choices.append(label)
                conv_map[label] = c.id
            return choices, conv_map

        def do_sign_in(first_name, last_name, password):
            result = auth_service.login(first_name, last_name, password)
            if not result.ok:
                return (
                    gr.update(), gr.update(visible=True), gr.update(visible=False), gr.update(visible=False),
                    gr.update(visible=False), _status_html(result.message, ok=False), "", "",
                    [], gr.update(choices=[]), {}, None, "", _format_conversation_usage_html(None)
                )
            user = result.user
            gr.Info(result.message)
            
            conversations = conv_storage.list_conversations(user.nom_util)
            choices, conv_map = _build_conv_choices(conversations)
            
            sidebar_user_html_str = f'<img src="https://ui-avatars.com/api/?name={user.nom_util}&background=random" /> <span>{user.full_name}</span>'
            
            return (
                user, gr.update(visible=False), gr.update(visible=False), gr.update(visible=False),
                gr.update(visible=True), "", _profile_card_md(user), _status_html(result.message, ok=True),
                [], gr.update(choices=choices, value=None), conv_map, None, sidebar_user_html_str,
                _format_conversation_usage_html(None)
            )

        signin_button.click(
            do_sign_in,
            inputs=[signin_first_name, signin_last_name, signin_password],
            outputs=[
                session_user, signin_page, signup_page, profile_page, conversation_page,
                signin_status, profile_info, profile_status,
                chatbot, conv_radio, conv_id_map, current_conv_id, sidebar_user_html, conv_metrics_html
            ]
        )

        go_to_profile_btn.click(lambda s: go_to_page("profile", s), inputs=[session_user], outputs=page_outputs)

        def do_sign_up(first_name, last_name, password, confirm):
            result = auth_service.register(password, confirm, first_name, last_name)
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
            ],
            outputs=[signup_page, signin_page, signup_status, signin_status],
        )

        def show_signup():
            return gr.update(visible=False), gr.update(visible=True), ""

        def show_signin():
            return gr.update(visible=False), gr.update(visible=True), ""

        go_to_signup.click(show_signup, outputs=[signin_page, signup_page, signup_status])
        go_to_signin.click(show_signin, outputs=[signup_page, signin_page, signin_status])

        def do_disconnect():
            return (
                None, gr.update(visible=True), gr.update(visible=False), gr.update(visible=False), "", "", "",
                gr.update(visible=False), gr.update(visible=True), gr.update(visible=False), "",
                [], gr.update(choices=[]), {}, None, "", _format_conversation_usage_html(None)
            )

        disconnect_button.click(
            do_disconnect,
            outputs=[
                session_user, signin_page, profile_page, conversation_page, signin_first_name, signin_last_name, signin_password,
                profile_edit_form, edit_profile_button, save_profile_button, profile_status,
                chatbot, conv_radio, conv_id_map, current_conv_id, sidebar_user_html, conv_metrics_html
            ]
        )

        def start_edit(user):
            if user is None:
                return gr.update(), gr.update(), gr.update(visible=False), gr.update(visible=True)
            return user.prenom, user.nom, gr.update(visible=True), gr.update(visible=False)

        edit_profile_button.click(
            start_edit,
            inputs=session_user,
            outputs=[edit_first_name, edit_last_name, profile_edit_form, edit_profile_button]
        ).then(lambda: gr.update(visible=True), outputs=save_profile_button)

        def do_save_profile(user, first_name, last_name):
            if user is None:
                return (
                    user, _status_html("Session expirée, merci de vous reconnecter.", ok=False), "",
                    gr.update(visible=False), gr.update(visible=True), gr.update(visible=False)
                )
            result = auth_service.update_profile(user, first_name, last_name)
            if not result.ok:
                return (
                    user, _status_html(result.message, ok=False), _profile_card_md(user),
                    gr.update(visible=True), gr.update(visible=False), gr.update(visible=True)
                )
            updated_user = result.user
            gr.Info(result.message)
            return (
                updated_user, _status_html(result.message, ok=True), _profile_card_md(updated_user),
                gr.update(visible=False), gr.update(visible=True), gr.update(visible=False)
            )

        save_profile_button.click(
            do_save_profile,
            inputs=[session_user, edit_first_name, edit_last_name],
            outputs=[session_user, profile_status, profile_info, profile_edit_form, edit_profile_button, save_profile_button]
        )
        # -------------------- Conversation: Core Chat Logic -------------------

        def add_user_msg(message, history):
            """Step 1: show user message immediately."""
            if not message:
                return gr.update(), history
            return "", history + [{"role": "user", "content": message}]

        def bot_respond(user, history, current_cid, cid_map):
            """Step 2: generate answer, record timing/token metrics, and save."""
            if not user or not history:
                yield history, current_cid, gr.update(), cid_map, gr.update()
                return

            raw_msg = history[-1]["content"]
            if isinstance(raw_msg, list):
                user_msg = " ".join([m.get("text", str(m)) if isinstance(m, dict) else str(m) for m in raw_msg])
            elif isinstance(raw_msg, tuple):
                user_msg = str(raw_msg[0]) if raw_msg else ""
            else:
                user_msg = str(raw_msg)
            
            if current_cid is None:
                title = user_msg[:50] + ("..." if len(user_msg) > 50 else "")
                conv = conv_storage.create_conversation(user.nom_util, title)
                current_cid = conv.id
                conv_storage.add_message(current_cid, "user", user_msg)
            else:
                conv_storage.add_message(current_cid, "user", user_msg)

            req_start = time.perf_counter()
            try:
                query_res = ask_database_with_metrics(user_msg)
                bot_md = _format_bot_response(
                    query_res.sql,
                    query_res.rows,
                    metrics=query_res.metrics,
                )
                m = query_res.metrics
                conv_storage.add_message(
                    current_cid,
                    "assistant",
                    bot_md,
                    query_res.sql,
                    duration_ms=m.total_duration_ms,
                    llm_duration_ms=m.llm_duration_ms,
                    sql_duration_ms=m.sql_duration_ms,
                    prompt_tokens=m.prompt_tokens if m.tokens_available else None,
                    completion_tokens=m.completion_tokens if m.tokens_available else None,
                    total_tokens=m.total_tokens if m.tokens_available else None,
                )
            except Exception as e:
                err_duration_ms = (time.perf_counter() - req_start) * 1000.0
                bot_md = (
                    f"**Erreur :** {str(e)}\n\n"
                    f"---\n**Temps :** {_format_duration_ms(err_duration_ms)}"
                )
                conv_storage.add_message(
                    current_cid,
                    "assistant",
                    bot_md,
                    duration_ms=err_duration_ms,
                )

            history.append({"role": "assistant", "content": bot_md})

            conversations = conv_storage.list_conversations(user.nom_util)
            choices, new_map = _build_conv_choices(conversations)
            
            selected_label = None
            for lbl, cid in new_map.items():
                if cid == current_cid:
                    selected_label = lbl
                    break

            usage = conv_storage.get_conversation_usage(current_cid)
            yield (
                history,
                current_cid,
                gr.update(choices=choices, value=selected_label),
                new_map,
                _format_conversation_usage_html(usage),
            )

        # Wire up chat submit
        chat_input.submit(
            add_user_msg,
            inputs=[chat_input, chatbot],
            outputs=[chat_input, chatbot]
        ).then(
            bot_respond,
            inputs=[session_user, chatbot, current_conv_id, conv_id_map],
            outputs=[chatbot, current_conv_id, conv_radio, conv_id_map, conv_metrics_html]
        )
        send_btn.click(
            add_user_msg,
            inputs=[chat_input, chatbot],
            outputs=[chat_input, chatbot]
        ).then(
            bot_respond,
            inputs=[session_user, chatbot, current_conv_id, conv_id_map],
            outputs=[chatbot, current_conv_id, conv_radio, conv_id_map, conv_metrics_html]
        )

        def do_new_conversation(user):
            empty_metrics_html = _format_conversation_usage_html(None)
            if not user:
                return [], None, gr.update(), empty_metrics_html
            conversations = conv_storage.list_conversations(user.nom_util)
            choices, _ = _build_conv_choices(conversations)
            return [], None, gr.update(choices=choices, value=None), empty_metrics_html

        new_chat_btn.click(
            do_new_conversation,
            inputs=[session_user],
            outputs=[chatbot, current_conv_id, conv_radio, conv_metrics_html]
        )

        def do_load_conversation(label, cmap):
            if not label or label not in cmap:
                return [], None, _format_conversation_usage_html(None)
            cid = cmap[label]
            messages = conv_storage.get_messages(cid)
            history = [
                {"role": m.role, "content": _format_history_message_content(m)}
                for m in messages
            ]
            usage = conv_storage.get_conversation_usage(cid)
            return history, cid, _format_conversation_usage_html(usage)

        conv_radio.change(
            do_load_conversation,
            inputs=[conv_radio, conv_id_map],
            outputs=[chatbot, current_conv_id, conv_metrics_html]
        )

        def do_search_conversations(query, user, cmap):
            if not user:
                return gr.update()
            conversations = conv_storage.list_conversations(user.nom_util)
            choices, _ = _build_conv_choices(conversations)
            if query:
                q = query.lower()
                choices = [c for c in choices if q in c.lower()]
            return gr.update(choices=choices)

        search_bar.change(
            do_search_conversations,
            inputs=[search_bar, session_user, conv_id_map],
            outputs=[conv_radio]
        )

    return demo

if __name__ == "__main__":
    build_app().launch(server_name="0.0.0.0", server_port=7860, share=False, theme=theme, css=custom_css, js=force_light_mode_js)
