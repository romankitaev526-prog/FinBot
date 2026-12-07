
from datetime import datetime
from decimal import Decimal

from database.db import get_connection


def format_money(amount_kopecks):
    amount = Decimal(amount_kopecks) / 100
    return f"{amount:,.2f}".replace(",", " ") + " руб."


def add_operation(operation_type, amount, category, telegram_id=None):
    if operation_type not in ("income", "expense"):
        raise ValueError("Недопустимый тип операции.")

    if not isinstance(amount, int) or amount <= 0:
        raise ValueError("Сумма должна быть положительным целым числом копеек.")

    if not category or not category.strip():
        raise ValueError("Категория не может быть пустой.")

    created_at = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )

    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO operations (
                type, amount_kopecks, category, created_at, telegram_id
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                operation_type,
                amount,
                category.strip(),
                created_at,
                telegram_id,
            )
        )

        return cursor.lastrowid


def get_operations(operation_type=None, category=None, telegram_id=None):
    query = """
        SELECT id, type, amount_kopecks, category, created_at
        FROM operations
        WHERE 1=1
    """

    parameters = []

    if telegram_id is not None:
        query += " AND telegram_id = ?"
        parameters.append(telegram_id)

    if operation_type:
        query += " AND type = ?"
        parameters.append(operation_type)

    if category:
        query += " AND category LIKE ?"
        parameters.append(f"%{category}%")

    query += " ORDER BY id DESC"

    with get_connection() as connection:
        return connection.execute(
            query, parameters
        ).fetchall()


def get_operation(operation_id, telegram_id=None):
    query = "SELECT * FROM operations WHERE id = ?"
    parameters = [operation_id]

    if telegram_id is not None:
        query += " AND telegram_id = ?"
        parameters.append(telegram_id)

    with get_connection() as connection:
        return connection.execute(
            query, parameters
        ).fetchone()


def update_operation(operation_id, field, value, telegram_id=None):
    allowed_fields = {"type", "amount_kopecks", "category"}

    if field not in allowed_fields:
        raise ValueError("Недопустимое поле для изменения.")

    if field == "type" and value not in ("income", "expense"):
        raise ValueError("Недопустимый тип операции.")

    if field == "amount_kopecks":
        if not isinstance(value, int) or value <= 0:
            raise ValueError("Сумма должна быть положительной.")

    if field == "category":
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Категория не может быть пустой.")
        value = value.strip()

    query = f"UPDATE operations SET {field} = ? WHERE id = ?"
    parameters = [value, operation_id]

    if telegram_id is not None:
        query += " AND telegram_id = ?"
        parameters.append(telegram_id)

    with get_connection() as connection:
        cursor = connection.execute(query, parameters)
        return cursor.rowcount > 0


def delete_operation(operation_id, telegram_id=None):
    query = "DELETE FROM operations WHERE id = ?"
    parameters = [operation_id]

    if telegram_id is not None:
        query += " AND telegram_id = ?"
        parameters.append(telegram_id)

    with get_connection() as connection:
        cursor = connection.execute(query, parameters)
        return cursor.rowcount > 0


def calculate_balance(operations):
    income = 0
    expense = 0

    for operation in operations:
        if operation["type"] == "income":
            income += operation["amount_kopecks"]
        elif operation["type"] == "expense":
            expense += operation["amount_kopecks"]

    return income, expense, income - expense


def get_expense_statistics(telegram_id=None):
    query = """
        SELECT category, SUM(amount_kopecks) AS total
        FROM operations
        WHERE type = 'expense'
    """

    parameters = []

    if telegram_id is not None:
        query += " AND telegram_id = ?"
        parameters.append(telegram_id)

    query += """
        GROUP BY category
        ORDER BY total DESC
    """

    with get_connection() as connection:
        return connection.execute(
            query, parameters
        ).fetchall()


def get_monthly_statistics(telegram_id, year, month):
    """
    Возвращает статистику пользователя за календарный месяц.

    Суммы хранятся и возвращаются в копейках.
    Месяц определяется по локальной дате в начале created_at,
    без преобразования часового пояса SQLite.
    """

    if not 1 <= month <= 12:
        raise ValueError("Месяц должен быть от 1 до 12.")

    month_key = f"{year:04d}-{month:02d}"

    with get_connection() as connection:
        totals = connection.execute(
            """
            SELECT
                COALESCE(
                    SUM(
                        CASE
                            WHEN type = 'income'
                            THEN amount_kopecks
                            ELSE 0
                        END
                    ),
                    0
                ) AS income,

                COALESCE(
                    SUM(
                        CASE
                            WHEN type = 'expense'
                            THEN amount_kopecks
                            ELSE 0
                        END
                    ),
                    0
                ) AS expense

            FROM operations
            WHERE telegram_id = ?
              AND substr(created_at, 1, 7) = ?
            """,
            (telegram_id, month_key)
        ).fetchone()

        categories = connection.execute(
            """
            SELECT
                category,
                SUM(amount_kopecks) AS total
            FROM operations
            WHERE telegram_id = ?
              AND type = 'expense'
              AND substr(created_at, 1, 7) = ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (telegram_id, month_key)
        ).fetchall()

    return {
        "income": totals["income"],
        "expense": totals["expense"],
        "balance": totals["income"] - totals["expense"],
        "categories": categories,
    }

def delete_month_operations(telegram_id, year, month):
    """
    Удаляет все операции пользователя за указанный месяц.
    Возвращает количество удалённых операций.
    """

    if not 1 <= month <= 12:
        raise ValueError("Месяц должен быть от 1 до 12.")

    month_key = f"{year:04d}-{month:02d}"

    with get_connection() as connection:
        cursor = connection.execute(
            """
            DELETE FROM operations
            WHERE telegram_id = ?
              AND substr(created_at, 1, 7) = ?
            """,
            (telegram_id, month_key)
        )

        return cursor.rowcount