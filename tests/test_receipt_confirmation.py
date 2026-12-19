import asyncio
import sys
import sqlite3

from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import database.db as db_module
import bot.receipt_handlers as handlers


TEST_DB = ROOT / "finbot_receipt_logic_test.db"
TEST_TELEGRAM_ID = 987654321000


class FakeMessage:
    def __init__(self):
        self.edited_text = None

    async def edit_text(self, text):
        self.edited_text = text


class FakeCallback:
    def __init__(self, receipt_id):
        self.data = f"receipt:confirm:{receipt_id}"
        self.from_user = SimpleNamespace(id=TEST_TELEGRAM_ID)
        self.message = FakeMessage()
        self.answers = []

    async def answer(self, text=None, show_alert=False):
        self.answers.append({
            "text": text,
            "show_alert": show_alert,
        })


class FakeState:
    def __init__(self):
        self.cleared = False

    async def clear(self):
        self.cleared = True


def prepare_test_data():
    db_module.DB_NAME = TEST_DB

    with handlers.get_connection() as connection:
        connection.execute(
            "DELETE FROM receipts WHERE telegram_id = ?",
            (TEST_TELEGRAM_ID,),
        )

        connection.execute(
            "DELETE FROM product_category_preferences WHERE telegram_id = ?",
            (TEST_TELEGRAM_ID,),
        )

        connection.execute(
            "DELETE FROM operations WHERE telegram_id = ?",
            (TEST_TELEGRAM_ID,),
        )

        cursor = connection.execute(
            """
            INSERT INTO receipts (
                telegram_id,
                image_path,
                total_kopecks,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, 'pending', datetime('now'), datetime('now'))
            """,
            (
                TEST_TELEGRAM_ID,
                "test_receipt.jpg",
                50000,
            ),
        )

        receipt_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO receipt_items (
                receipt_id,
                position,
                name,
                quantity,
                total_price_kopecks,
                category,
                suggested_category
            )
            VALUES
                (?, 1, 'Мандарины', '1', 15000, 'Продукты', 'Продукты'),
                (?, 2, 'Гирлянда', '1', 35000, 'Другое', 'Продукты')
            """,
            (receipt_id, receipt_id),
        )

    return receipt_id


def check_database(receipt_id):
    with handlers.get_connection() as connection:
        receipt = connection.execute(
            """
            SELECT status, operation_id
            FROM receipts
            WHERE id = ?
            """,
            (receipt_id,),
        ).fetchone()

        operations = connection.execute(
            """
            SELECT o.type, o.amount_kopecks, o.category
            FROM receipt_operations ro
            JOIN operations o ON o.id = ro.operation_id
            WHERE ro.receipt_id = ?
            ORDER BY o.category
            """,
            (receipt_id,),
        ).fetchall()

        preference = connection.execute(
            """
            SELECT category, selection_count
            FROM product_category_preferences
            WHERE telegram_id = ?
              AND product_key = ?
            """,
            (
                TEST_TELEGRAM_ID,
                handlers.product_key("Гирлянда"),
            ),
        ).fetchone()

        foreign_keys = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    assert receipt["status"] == "confirmed", receipt["status"]
    assert receipt["operation_id"] is None, receipt["operation_id"]

    assert len(operations) == 2, len(operations)

    actual = {
        row["category"]: (row["type"], row["amount_kopecks"])
        for row in operations
    }

    expected = {
        "Продукты": ("expense", 15000),
        "Другое": ("expense", 35000),
    }

    assert actual == expected, actual

    assert preference is not None, "Предпочтение не сохранено"
    assert preference["category"] == "Другое"
    assert preference["selection_count"] == 1

    assert not foreign_keys, foreign_keys

    print("\nПРОВЕРКА БАЗЫ ПРОЙДЕНА")
    print("Статус чека:", receipt["status"])
    print("Создано операций:", len(operations))

    for row in operations:
        print(
            f"{row['category']}: "
            f"{row['amount_kopecks'] / 100:.2f} RUB"
        )

    print(
        "Предпочтение:",
        preference["category"],
        "| выборов:",
        preference["selection_count"],
    )

    print("Ошибок внешних ключей:", len(foreign_keys))


async def run_test():
    if not TEST_DB.exists():
        raise FileNotFoundError(TEST_DB)

    handlers.get_user_language = lambda telegram_id: "ru"

    receipt_id = prepare_test_data()

    callback = FakeCallback(receipt_id)
    state = FakeState()

    print("Первое подтверждение...")
    await handlers.receipt_callback(callback, state)

    assert state.cleared, "FSM не очищен"
    assert callback.message.edited_text is not None

    check_database(receipt_id)

    print("\nПовторное подтверждение...")
    second_callback = FakeCallback(receipt_id)
    second_state = FakeState()

    await handlers.receipt_callback(second_callback, second_state)

    assert len(second_callback.answers) > 0
    assert second_callback.answers[0]["show_alert"] is True

    with handlers.get_connection() as connection:
        operation_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM receipt_operations
            WHERE receipt_id = ?
            """,
            (receipt_id,),
        ).fetchone()[0]

    assert operation_count == 2, operation_count

    print("Повторное подтверждение отклонено.")
    print("Дубликатов операций нет.")

    print("\nВСЕ ТЕСТЫ ПРОЙДЕНЫ")


if __name__ == "__main__":
    asyncio.run(run_test())
