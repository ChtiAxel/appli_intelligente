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
    duration_ms: Optional[float] = None
    llm_duration_ms: Optional[float] = None
    sql_duration_ms: Optional[float] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None


@dataclass(frozen=True, slots=True)
class ConversationUsage:
    """Aggregated token consumption and duration for a conversation."""

    conversation_id: int
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    total_duration_ms: float = 0.0
    request_count: int = 0

    @property
    def average_duration_ms(self) -> float:
        """Average execution time per request in milliseconds."""
        if self.request_count <= 0:
            return 0.0
        return self.total_duration_ms / self.request_count


_MESSAGE_METRIC_COLUMNS: tuple[tuple[str, str], ...] = (
    ("duration_ms", "DOUBLE NULL"),
    ("llm_duration_ms", "DOUBLE NULL"),
    ("sql_duration_ms", "DOUBLE NULL"),
    ("prompt_tokens", "INT NULL"),
    ("completion_tokens", "INT NULL"),
    ("total_tokens", "INT NULL"),
)


def summarize_messages_usage(
    conversation_id: int, messages: list[Message]
) -> ConversationUsage:
    """Aggregate token and timing metrics across assistant messages."""
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0
    total_duration_ms = 0.0
    request_count = 0

    for msg in messages:
        if msg.role != "assistant":
            continue
        has_metrics = any(
            v is not None
            for v in (
                msg.duration_ms,
                msg.prompt_tokens,
                msg.completion_tokens,
                msg.total_tokens,
            )
        )
        if not has_metrics:
            continue
        request_count += 1
        p_tok = msg.prompt_tokens or 0
        c_tok = msg.completion_tokens or 0
        t_tok = msg.total_tokens if msg.total_tokens is not None else (p_tok + c_tok)
        prompt_tokens += p_tok
        completion_tokens += c_tok
        total_tokens += t_tok
        total_duration_ms += float(msg.duration_ms or 0.0)

    return ConversationUsage(
        conversation_id=conversation_id,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        total_duration_ms=total_duration_ms,
        request_count=request_count,
    )


class ConversationStorage:
    """Read/write access to ``conversations`` and ``messages`` tables."""

    def ensure_schema(self) -> None:
        """Create the conversations and messages tables and migrate missing columns."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id          INT AUTO_INCREMENT PRIMARY KEY,
                    nom_util    VARCHAR(50)  NOT NULL,
                    title       VARCHAR(255) NOT NULL DEFAULT 'Nouvelle conversation',
                    created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id                INT AUTO_INCREMENT PRIMARY KEY,
                    conversation_id   INT          NOT NULL,
                    role              ENUM('user', 'assistant') NOT NULL,
                    content           TEXT         NOT NULL,
                    sql_generated     TEXT,
                    duration_ms       DOUBLE       NULL,
                    llm_duration_ms   DOUBLE       NULL,
                    sql_duration_ms   DOUBLE       NULL,
                    prompt_tokens     INT          NULL,
                    completion_tokens INT          NULL,
                    total_tokens      INT          NULL,
                    created_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations(id) ON DELETE CASCADE
                )
                """
            )
            cursor.execute(
                """
                SELECT COLUMN_NAME
                FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'messages'
                """
            )
            existing_cols = {row["COLUMN_NAME"] for row in cursor.fetchall()}
            if existing_cols:
                for col_name, col_def in _MESSAGE_METRIC_COLUMNS:
                    if col_name not in existing_cols:
                        cursor.execute(
                            f"ALTER TABLE messages ADD COLUMN {col_name} {col_def}"
                        )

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
        duration_ms: Optional[float] = None,
        llm_duration_ms: Optional[float] = None,
        sql_duration_ms: Optional[float] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        total_tokens: Optional[int] = None,
    ) -> Message:
        """Add a message (with optional timing and token metrics) to a conversation."""
        if total_tokens is None and (
            prompt_tokens is not None or completion_tokens is not None
        ):
            total_tokens = (prompt_tokens or 0) + (completion_tokens or 0)

        with db.transaction() as cursor:
            cursor.execute(
                """
                INSERT INTO messages
                    (conversation_id, role, content, sql_generated,
                     duration_ms, llm_duration_ms, sql_duration_ms,
                     prompt_tokens, completion_tokens, total_tokens)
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
        """Aggregate token usage and execution time for a conversation."""
        with db.transaction() as cursor:
            cursor.execute(
                """
                SELECT
                    COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                    COALESCE(
                        SUM(COALESCE(total_tokens, COALESCE(prompt_tokens, 0) + COALESCE(completion_tokens, 0))),
                        0
                    ) AS total_tokens,
                    COALESCE(SUM(duration_ms), 0.0) AS total_duration_ms,
                    COUNT(
                        CASE
                            WHEN duration_ms IS NOT NULL
                              OR prompt_tokens IS NOT NULL
                              OR completion_tokens IS NOT NULL
                              OR total_tokens IS NOT NULL
                            THEN 1
                        END
                    ) AS request_count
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
