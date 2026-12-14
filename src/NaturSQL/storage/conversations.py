"""Persistence adapter for conversation history.

Stores conversation threads and their messages in the ``appia`` database.
Each conversation belongs to a user (``nom_util``) and contains ordered
messages with roles ('user' or 'assistant').
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from NaturSQL.storage import db


@dataclass
class Conversation:
    """A conversation thread."""

    id: int
    nom_util: str
    title: str
    created_at: datetime


@dataclass
class Message:
    """A single message in a conversation."""

    id: int
    conversation_id: int
    role: str
    content: str
    sql_generated: Optional[str]
    created_at: datetime
    duration_ms: float | None = None
    llm_duration_ms: float | None = None
    sql_duration_ms: float | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True, slots=True)
class ConversationUsage:
    conversation_id: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_duration_ms: float = 0.0
    request_count: int = 0

    @property
    def average_duration_ms(self) -> float:
        if self.request_count == 0:
            return 0.0
        return self.total_duration_ms / self.request_count


def summarize_messages_usage(
    conversation_id: int, messages: list[Message]
) -> ConversationUsage:
    assistant_messages = [message for message in messages if message.role == "assistant"]
    measured = [
        message
        for message in assistant_messages
        if any(
            value is not None
            for value in (
                message.duration_ms,
                message.prompt_tokens,
                message.completion_tokens,
                message.total_tokens,
            )
        )
    ]
    return ConversationUsage(
        conversation_id=conversation_id,
        prompt_tokens=sum(message.prompt_tokens or 0 for message in assistant_messages),
        completion_tokens=sum(
            message.completion_tokens or 0 for message in assistant_messages
        ),
        total_tokens=sum(message.total_tokens or 0 for message in assistant_messages),
        total_duration_ms=sum(message.duration_ms or 0.0 for message in measured),
        request_count=len(measured),
    )


@dataclass
class Feedback:
    """A user feedback entry for a message or conversation."""

    id: int
    conversation_id: int
    message_id: Optional[int]
    rating: int
    comment: Optional[str]
    created_at: datetime


class ConversationStorage:
    """Read/write access to ``conversations`` and ``messages`` tables."""

    def ensure_schema(self) -> None:
        """Create the conversations and messages tables if they don't exist."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id          INT AUTO_INCREMENT PRIMARY KEY,
                    nom_util    VARCHAR(255) NOT NULL,
                    title       VARCHAR(255) NOT NULL DEFAULT 'Nouvelle conversation',
                    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            try:
                cursor.execute(
                    "ALTER TABLE conversations MODIFY COLUMN nom_util VARCHAR(255) NOT NULL"
                )
            except Exception:
                pass
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id               INT AUTO_INCREMENT PRIMARY KEY,
                    conversation_id  INT          NOT NULL,
                    role             ENUM('user', 'assistant') NOT NULL,
                    content          TEXT         NOT NULL,
                    sql_generated    TEXT,
                    duration_ms      DOUBLE       NULL,
                    llm_duration_ms  DOUBLE       NULL,
                    sql_duration_ms  DOUBLE       NULL,
                    prompt_tokens    BIGINT       NULL,
                    completion_tokens BIGINT      NULL,
                    total_tokens     BIGINT       NULL,
                    created_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                "SELECT COLUMN_NAME FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
                ("messages",),
            )
            existing_columns = {
                row["COLUMN_NAME"] for row in cursor.fetchall()
            }
            metric_columns = {
                "duration_ms": "DOUBLE NULL",
                "llm_duration_ms": "DOUBLE NULL",
                "sql_duration_ms": "DOUBLE NULL",
                "prompt_tokens": "BIGINT NULL",
                "completion_tokens": "BIGINT NULL",
                "total_tokens": "BIGINT NULL",
            }
            for name, sql_type in metric_columns.items():
                if name not in existing_columns:
                    cursor.execute(
                        f"ALTER TABLE messages ADD COLUMN {name} {sql_type}"
                    )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS message_feedbacks (
                    id               INT AUTO_INCREMENT PRIMARY KEY,
                    conversation_id  INT          NOT NULL,
                    message_id       INT          NULL,
                    rating           TINYINT      NOT NULL,
                    comment          TEXT         NULL,
                    created_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE,
                    FOREIGN KEY (message_id)
                        REFERENCES messages(id) ON DELETE CASCADE
                )
                """
            )
            try:
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_conversations_nom_util ON conversations (nom_util)"
                )
            except Exception:
                pass
            try:
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_messages_conversation_created "
                    "ON messages (conversation_id, created_at, id)"
                )
            except Exception:
                pass
            # Règles retenues à partir des corrections validées par les utilisateurs.
            # Volontairement indépendantes des conversations (et des comptes) : elles
            # survivent à la suppression d'une discussion, d'un historique ou d'un compte.
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS learned_rules (
                    id               INT AUTO_INCREMENT PRIMARY KEY,
                    rule_text        VARCHAR(500) NOT NULL,
                    source_question  VARCHAR(500) NULL,
                    created_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    # --- Règles apprises (corrections validées) ----------------------------------

    RULE_MAX_CHARS = 300
    QUESTION_MAX_CHARS = 200

    @staticmethod
    def _one_line(text: Optional[str], limit: int) -> str:
        return " ".join((text or "").split())[:limit]

    def add_learned_rule(self, rule_text: str, source_question: Optional[str] = None) -> bool:
        """Enregistre une règle ; renvoie False si elle est vide ou déjà connue."""
        rule = self._one_line(rule_text, self.RULE_MAX_CHARS)
        if not rule:
            return False
        question = self._one_line(source_question, self.QUESTION_MAX_CHARS) or None
        with db.transaction() as cursor:
            cursor.execute("SELECT id FROM learned_rules WHERE LOWER(rule_text) = LOWER(%s) LIMIT 1", (rule,))
            if cursor.fetchone():
                return False
            cursor.execute(
                "INSERT INTO learned_rules (rule_text, source_question) VALUES (%s, %s)",
                (rule, question),
            )
        return True

    def list_learned_rules(self, limit: int = 20) -> list[tuple[str, Optional[str]]]:
        """Les règles les plus récentes, sous la forme (règle, question d'origine)."""
        with db.transaction() as cursor:
            cursor.execute(
                "SELECT rule_text, source_question FROM learned_rules ORDER BY id DESC LIMIT %s",
                (int(limit),),
            )
            return [(row["rule_text"], row["source_question"]) for row in cursor.fetchall()]

    def create_conversation(
        self, nom_util: str, title: str = "Nouvelle conversation"
    ) -> Conversation:
        """Create a new conversation for the given user."""
        with db.transaction() as cursor:
            cursor.execute(
                "INSERT INTO conversations (nom_util, title) VALUES (%s, %s)",
                (nom_util, title[:255]),
            )
            conv_id = cursor.lastrowid
        return Conversation(
            id=conv_id,
            nom_util=nom_util,
            title=title[:255],
            created_at=datetime.now(),
        )

    def list_conversations(self, nom_util: str) -> list[Conversation]:
        """List all conversations for a user, most recent first."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                SELECT id, nom_util, title, created_at
                FROM conversations
                WHERE nom_util = %s
                ORDER BY created_at DESC
                """,
                (nom_util,),
            )
            rows = cursor.fetchall()
        return [Conversation(**row) for row in rows]

    def add_message(
        self,
        conversation_id: int,
        role: str,
        content: str,
        sql_generated: Optional[str] = None,
        duration_ms: float | None = None,
        llm_duration_ms: float | None = None,
        sql_duration_ms: float | None = None,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        total_tokens: int | None = None,
    ) -> Message:
        """Add a message to a conversation."""
        if total_tokens is None and prompt_tokens is not None and completion_tokens is not None:
            total_tokens = prompt_tokens + completion_tokens
        with db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO messages
                    (conversation_id, role, content, sql_generated, duration_ms,
                     llm_duration_ms, sql_duration_ms, prompt_tokens, completion_tokens,
                     total_tokens)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    conversation_id,
                    role,
                    content,
                    sql_generated,
                    duration_ms,
                    llm_duration_ms,
                    sql_duration_ms,
                    prompt_tokens,
                    completion_tokens,
                    total_tokens,
                ),
            )
            msg_id = cursor.lastrowid
        return Message(
            id=msg_id,
            conversation_id=conversation_id,
            role=role,
            content=content,
            sql_generated=sql_generated,
            created_at=datetime.now(),
            duration_ms=duration_ms,
            llm_duration_ms=llm_duration_ms,
            sql_duration_ms=sql_duration_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )

    def get_messages(self, conversation_id: int) -> list[Message]:
        """Get all messages for a conversation, oldest first."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                SELECT id, conversation_id, role, content, sql_generated, created_at,
                       duration_ms, llm_duration_ms, sql_duration_ms,
                       prompt_tokens, completion_tokens, total_tokens
                FROM messages
                WHERE conversation_id = %s
                ORDER BY created_at ASC, id ASC
                """,
                (conversation_id,),
            )
            rows = cursor.fetchall()
        return [Message(**row) for row in rows]

    def get_conversation_usage(self, conversation_id: int) -> ConversationUsage:
            """Return aggregate token and latency metrics for assistant responses."""
            with db.transaction() as cursor:
                cursor.execute(
                    """
                    SELECT COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                           COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                           COALESCE(SUM(total_tokens), 0) AS total_tokens,
                           COALESCE(SUM(duration_ms), 0) AS total_duration_ms,
                           SUM(CASE
                               WHEN duration_ms IS NOT NULL OR total_tokens IS NOT NULL
                               THEN 1 ELSE 0
                           END) AS request_count
                    FROM messages
                    WHERE conversation_id = %s AND role = 'assistant'
                    """,
                    (conversation_id,),
                )
                row = cursor.fetchone() or {}
            return ConversationUsage(
                conversation_id=conversation_id,
                prompt_tokens=int(row.get("prompt_tokens") or 0),
                completion_tokens=int(row.get("completion_tokens") or 0),
                total_tokens=int(row.get("total_tokens") or 0),
                total_duration_ms=float(row.get("total_duration_ms") or 0.0),
                request_count=int(row.get("request_count") or 0),
            )

    def rename_conversation(self, conversation_id: int, new_title: str) -> bool:
        """Rename a conversation."""
        clean_title = (new_title or "").strip()[:255]
        if not clean_title:
            return False
        with db.transaction() as cursor:
            cursor.execute(
                "UPDATE conversations SET title = %s WHERE id = %s",
                (clean_title, conversation_id),
            )
            return cursor.rowcount > 0

    def delete_conversation(self, conversation_id: int) -> bool:
        """Delete a conversation and its cascaded messages."""
        with db.transaction() as cursor:
            cursor.execute("DELETE FROM conversations WHERE id = %s", (conversation_id,))
            return cursor.rowcount > 0

    def delete_all_conversations(self, nom_util: str) -> bool:
        """Delete all conversations and cascaded messages for a user."""
        with db.transaction() as cursor:
            cursor.execute("DELETE FROM conversations WHERE nom_util = %s", (nom_util,))
            return cursor.rowcount > 0

    def add_feedback(
        self,
        conversation_id: int,
        rating: int,
        message_id: Optional[int] = None,
        comment: Optional[str] = None,
    ) -> int:
        """Record user feedback (rating: +1 or -1, optional comment) for a message/conversation."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO message_feedbacks
                    (conversation_id, message_id, rating, comment)
                VALUES (%s, %s, %s, %s)
                """,
                (conversation_id, message_id, rating, comment),
            )
            return cursor.lastrowid

    def get_feedbacks(self, conversation_id: int) -> list[Feedback]:
        """Get all feedbacks recorded for a conversation."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                SELECT id, conversation_id, message_id, rating, comment, created_at
                FROM message_feedbacks
                WHERE conversation_id = %s
                ORDER BY created_at ASC
                """,
                (conversation_id,),
            )
            rows = cursor.fetchall()
        return [Feedback(**row) for row in rows]

    def get_last_exchange(
        self, conversation_id: int
    ) -> tuple[Optional[Message], Optional[Message]]:
        """Return (original_user_message, last_assistant_message) before any trailing correction."""
        messages = self.get_messages(conversation_id)
        last_assistant: Optional[Message] = None
        assistant_index = -1
        for i in range(len(messages) - 1, -1, -1):
            if messages[i].role == "assistant":
                last_assistant = messages[i]
                assistant_index = i
                break
        if last_assistant is None:
            return None, None
        original_user: Optional[Message] = None
        for i in range(assistant_index - 1, -1, -1):
            if messages[i].role == "user":
                original_user = messages[i]
                break
        return original_user, last_assistant
    def get_user_activity_stats(self, nom_util: str) -> dict[str, int]:
        """Retrieve activity counts (total conversations and total user questions) for a user."""
        with db.transaction() as cursor:
            cursor.execute(
                "SELECT COUNT(*) AS total_conversations FROM conversations WHERE nom_util = %s",
                (nom_util,),
            )
            row_conv = cursor.fetchone()
            conv_count = 0
            if row_conv:
                if isinstance(row_conv, dict):
                    conv_count = row_conv.get("total_conversations") or 0
                elif isinstance(row_conv, (list, tuple)) and len(row_conv) > 0:
                    conv_count = row_conv[0] or 0

            cursor.execute(
                """
                SELECT COUNT(*) AS total_questions
                FROM messages m
                INNER JOIN conversations c ON m.conversation_id = c.id
                WHERE c.nom_util = %s AND m.role = 'user'
                """,
                (nom_util,),
            )
            row_questions = cursor.fetchone()
            question_count = 0
            if row_questions:
                if isinstance(row_questions, dict):
                    question_count = row_questions.get("total_questions") or 0
                elif isinstance(row_questions, (list, tuple)) and len(row_questions) > 0:
                    question_count = row_questions[0] or 0

        return {
            "conversations": int(conv_count or 0),
            "questions": int(question_count or 0),
            "total_conversations": int(conv_count or 0),
            "total_questions": int(question_count or 0),
            "conversations_count": int(conv_count or 0),
            "questions_count": int(question_count or 0),
        }

    get_user_stats = get_user_activity_stats

    def get_full_user_history(self, nom_util: str) -> list[dict]:
        """Retrieve all conversations and their ordered messages for RGPD data export."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                SELECT c.id AS conversation_id, c.title AS conversation_title,
                       c.created_at AS conversation_created_at,
                       m.id AS message_id, m.role, m.content, m.sql_generated,
                       m.created_at AS message_created_at
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                WHERE c.nom_util = %s
                ORDER BY c.created_at DESC, c.id DESC,
                         m.created_at ASC, m.id ASC
                """,
                (nom_util,),
            )
            rows = cursor.fetchall()

        history_by_id: dict[int, dict] = {}
        for row in rows:
            conversation_id = row["conversation_id"]
            conversation = history_by_id.setdefault(
                conversation_id,
                {
                    "conversation_id": conversation_id,
                    "title": row["conversation_title"],
                    "created_at": (
                        row["conversation_created_at"].isoformat()
                        if row["conversation_created_at"]
                        else None
                    ),
                    "messages": [],
                },
            )
            if row["message_id"] is not None:
                conversation["messages"].append(
                    {
                        "id": row["message_id"],
                        "role": row["role"],
                        "content": row["content"],
                        "sql_generated": row["sql_generated"],
                        "created_at": (
                            row["message_created_at"].isoformat()
                            if row["message_created_at"]
                            else None
                        ),
                    }
                )
        return list(history_by_id.values())
        return list(history_by_id.values())
