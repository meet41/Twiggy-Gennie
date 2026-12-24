from typing import Literal, TypedDict

from app.database import database_connection


class StoredChatMessage(TypedDict):
    id: int
    role: Literal["user", "assistant"]
    content: str
    created_at: str


def append_chat_message(
    user_id: str,
    role: Literal["user", "assistant"],
    content: str,
) -> None:
    text = content.strip()
    if not text:
        return
    with database_connection() as connection:
        connection.execute(
            """
            INSERT INTO chat_messages (user_id, role, content)
            VALUES (?, ?, ?)
            """,
            (user_id, role, text),
        )


def get_chat_history(
    user_id: str,
    limit: int = 50,
) -> list[StoredChatMessage]:
    with database_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, role, content, created_at
            FROM (
                SELECT id, role, content, created_at
                FROM chat_messages
                WHERE user_id = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
            """,
            (user_id, limit),
        ).fetchall()

    return [
        {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def clear_chat_history(user_id: str) -> None:
    with database_connection() as connection:
        connection.execute(
            "DELETE FROM chat_messages WHERE user_id = ?",
            (user_id,),
        )
