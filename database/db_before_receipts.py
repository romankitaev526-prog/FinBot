
import os
import sqlite3
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv


DB_NAME = Path(__file__).resolve().parent.parent / "finbot.db"


def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    """Create the database and safely migrate the existing schema."""

    load_dotenv()

    owner_id = os.getenv("TELEGRAM_OWNER_ID")
    owner_id = int(owner_id) if owner_id else None

    with get_connection() as connection:
        table_exists = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name = 'operations'
            """
        ).fetchone()

        if not table_exists:
            connection.execute("""
                CREATE TABLE operations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL,
                    amount_kopecks INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    telegram_id INTEGER
                )
            """)
        else:
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(operations)"
                )
            }

            if "amount" in columns and "amount_kopecks" not in columns:
                if owner_id is None:
                    raise ValueError(
                        "В .env не указан TELEGRAM_OWNER_ID. "
                        "Миграция старых операций остановлена."
                    )

                connection.execute("""
                    CREATE TABLE operations_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        type TEXT NOT NULL,
                        amount_kopecks INTEGER NOT NULL,
                        category TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        telegram_id INTEGER
                    )
                """)

                if "created_at" in columns:
                    connection.execute("""
                        INSERT INTO operations_new (
                            id, type, amount_kopecks,
                            category, created_at, telegram_id
                        )
                        SELECT
                            id,
                            type,
                            CAST(ROUND(amount * 100) AS INTEGER),
                            category,
                            created_at,
                            ?
                        FROM operations
                    """, (owner_id,))
                else:
                    current_time = datetime.now().astimezone().isoformat(
                        timespec="seconds"
                    )
                    connection.execute("""
                        INSERT INTO operations_new (
                            id, type, amount_kopecks,
                            category, created_at, telegram_id
                        )
                        SELECT
                            id,
                            type,
                            CAST(ROUND(amount * 100) AS INTEGER),
                            category,
                            ?,
                            ?
                        FROM operations
                    """, (current_time, owner_id))

                connection.execute("DROP TABLE operations")
                connection.execute(
                    "ALTER TABLE operations_new RENAME TO operations"
                )

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(operations)"
                )
            }

            if "telegram_id" not in columns:
                connection.execute(
                    "ALTER TABLE operations ADD COLUMN telegram_id INTEGER"
                )

            if owner_id is not None:
                connection.execute(
                    """
                    UPDATE operations
                    SET telegram_id = ?
                    WHERE telegram_id IS NULL
                    """,
                    (owner_id,)
                )

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_operations_type
            ON operations(type)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_operations_category
            ON operations(category)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_operations_telegram_id
            ON operations(telegram_id)
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS user_settings (
                telegram_id INTEGER PRIMARY KEY,
                language TEXT NOT NULL DEFAULT 'ru'
            )
        """)

        # Migration: store the main menu message identifiers.
        settings_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(user_settings)"
            )
        }

        if "menu_chat_id" not in settings_columns:
            connection.execute(
                "ALTER TABLE user_settings ADD COLUMN menu_chat_id INTEGER"
            )

        if "menu_message_id" not in settings_columns:
            connection.execute(
                "ALTER TABLE user_settings ADD COLUMN menu_message_id INTEGER"
            )

        connection.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('income', 'expense')),
                name TEXT NOT NULL,
                UNIQUE(telegram_id, type, name)
            )
        """)


def get_user_language(telegram_id):
    with get_connection() as connection:
        result = connection.execute(
            """
            SELECT language
            FROM user_settings
            WHERE telegram_id = ?
            """,
            (telegram_id,)
        ).fetchone()

        return result["language"] if result else "ru"


def set_user_language(telegram_id, language):
    if language not in ("ru", "en"):
        raise ValueError("Unsupported language.")

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_settings (telegram_id, language)
            VALUES (?, ?)
            ON CONFLICT(telegram_id)
            DO UPDATE SET language = excluded.language
            """,
            (telegram_id, language)
        )


def save_menu_message(telegram_id, chat_id, message_id):
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_settings (
                telegram_id,
                menu_chat_id,
                menu_message_id
            )
            VALUES (?, ?, ?)
            ON CONFLICT(telegram_id)
            DO UPDATE SET
                menu_chat_id = excluded.menu_chat_id,
                menu_message_id = excluded.menu_message_id
            """,
            (telegram_id, chat_id, message_id)
        )


def get_menu_message(telegram_id):
    with get_connection() as connection:
        result = connection.execute(
            """
            SELECT menu_chat_id, menu_message_id
            FROM user_settings
            WHERE telegram_id = ?
            """,
            (telegram_id,)
        ).fetchone()

        if not result:
            return None

        if result["menu_chat_id"] is None or result["menu_message_id"] is None:
            return None

        return result["menu_chat_id"], result["menu_message_id"]
