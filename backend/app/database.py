import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[1] / "data" / "twiggy.db"


def _database_path() -> Path:
    configured_path = os.environ.get("TWIGGY_DB_PATH")
    return Path(configured_path) if configured_path else DEFAULT_DATABASE_PATH


@contextmanager
def database_connection() -> Iterator[sqlite3.Connection]:
    database_path = _database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            token_hash TEXT NOT NULL UNIQUE,
            diet TEXT NOT NULL,
            allergens_json TEXT NOT NULL,
            city TEXT NOT NULL,
            budget INTEGER NOT NULL,
            address TEXT,
            email TEXT,
            password_hash TEXT,
            name TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS user_sessions (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS cart_items (
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            dish_id TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            PRIMARY KEY (user_id, dish_id)
        );

        CREATE TABLE IF NOT EXISTS order_confirmations (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            confirmation_hash TEXT NOT NULL UNIQUE,
            cart_snapshot_json TEXT NOT NULL,
            total INTEGER NOT NULL,
            expires_at TEXT NOT NULL,
            consumed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id),
            confirmation_hash TEXT NOT NULL UNIQUE,
            status TEXT NOT NULL CHECK (
                status IN (
                    'PLACED',
                    'ACCEPTED',
                    'PREPARING',
                    'OUT_FOR_DELIVERY',
                    'DELIVERED',
                    'CANCELLED'
                )
            ),
            total INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS order_items (
            order_id TEXT NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
            dish_id TEXT NOT NULL,
            dish_name TEXT NOT NULL,
            unit_price INTEGER NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity > 0),
            PRIMARY KEY (order_id, dish_id)
        );

        CREATE TABLE IF NOT EXISTS chat_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS chat_messages_user_idx
        ON chat_messages(user_id, id);
        """
    )
    user_columns = {
        row["name"] for row in connection.execute("PRAGMA table_info(users)")
    }
    for column, definition in (
        ("email", "TEXT"),
        ("password_hash", "TEXT"),
        ("name", "TEXT"),
    ):
        if column not in user_columns:
            connection.execute(
                f"ALTER TABLE users ADD COLUMN {column} {definition}"
            )
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS users_email_unique
        ON users(email)
        WHERE email IS NOT NULL
        """
    )
    try:
        with connection:
            yield connection
    finally:
        connection.close()
