import sqlite3
from contextlib import closing
from pathlib import Path

from langchain.messages import AIMessage, HumanMessage

DB_PATH = Path(__file__).resolve().with_name("chat_history.db")


def init_chat_db() -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS chat_turns (
                id INTEGER PRIMARY KEY,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                answer TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_chat_turns_session
            ON chat_turns (session_id, id)
        """)


def get_chat_history(session_id: str, limit: int = 10):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        turns = conn.execute(
            """
            SELECT question, answer
            FROM chat_turns
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()

    # Query the newest turns first, then present them oldest first.
    # return "\n\n".join(
    #     f"User: {question}\nAssistant: {answer}"
    #     for question, answer in reversed(turns)
    # )

    messages = []

    for question, answer in reversed(turns):
        messages.append(HumanMessage(content=question))
        messages.append(AIMessage(content=answer))

    return messages


def save_chat_turn(session_id: str, question: str, answer: str) -> None:
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute(
            """
            INSERT INTO chat_turns (session_id, question, answer)
            VALUES (?, ?, ?)
            """,
            (session_id, question, answer),
        )
