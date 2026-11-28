import sqlite3
from pathlib import Path
from datetime import datetime


# Database file is located in the project root.
DB_NAME = Path(__file__).resolve().parent.parent / "finbot.db"


def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    """Create the database and migrate the old schema if necessary."""

    with get_connection() as connection:
        cursor = connection.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name='operations'"
        )

        table_exists = cursor.fetchone()

        if not table_exists:
            connection.execute("""
                CREATE TABLE operations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL,
                    amount_kopecks INTEGER NOT NULL,
                    category TEXT NOT NULL,
                    created_at TEXT NOT NULL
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
                connection.execute("""
                    CREATE TABLE operations_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        type TEXT NOT NULL,
                        amount_kopecks INTEGER NOT NULL,
                        category TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                """)

                connection.execute("""
                    INSERT INTO operations_new (
                        id, type, amount_kopecks, category, created_at
                    )
                    SELECT
                        id,
                        type,
                        CAST(ROUND(amount * 100) AS INTEGER),
                        category,
                        ?
                    FROM operations
                """, (
                    datetime.now().astimezone().isoformat(timespec="seconds"),
                ))

                connection.execute("DROP TABLE operations")
                connection.execute(
                    "ALTER TABLE operations_new RENAME TO operations"
                )

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_operations_type
            ON operations(type)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_operations_category
            ON operations(category)
        """)
