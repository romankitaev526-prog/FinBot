
import sqlite3
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP


# ==================================================
# НАСТРОЙКИ
# ==================================================

DB_NAME = Path(__file__).resolve().parent / "finbot.db"


# ==================================================
# РАБОТА С БАЗОЙ ДАННЫХ
# ==================================================

def get_connection():
    connection = sqlite3.connect(DB_NAME)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    """Создаёт базу и при необходимости обновляет её структуру."""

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

            # Перенос старой структуры базы на новую.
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
                """, (datetime.now().astimezone().isoformat(timespec="seconds"),))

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


# ==================================================
# ПРОВЕРКА ДАННЫХ
# ==================================================

def input_amount():
    """Запрашивает и проверяет денежную сумму."""

    while True:
        value = input("Сумма: ").strip().replace(",", ".")

        try:
            amount = Decimal(value)

            if not amount.is_finite() or amount <= 0:
                print("Сумма должна быть положительным числом.")
                continue

            amount = amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

            if amount <= 0:
                print("Сумма должна быть больше нуля.")
                continue

            return int(amount * 100)

        except InvalidOperation:
            print("Ошибка! Введи корректную сумму, например 1500 или 1500.50.")


def input_category():
    """Запрашивает категорию."""

    while True:
        category = input("Категория: ").strip()

        if category:
            return category

        print("Категория не может быть пустой.")


def format_money(amount_kopecks):
    """Преобразует копейки в строку с рублями."""

    amount = Decimal(amount_kopecks) / 100
    return f"{amount:,.2f}".replace(",", " ") + " руб."


# ==================================================
# ДОБАВЛЕНИЕ ОПЕРАЦИЙ
# ==================================================

def add_operation(operation_type):
    """Добавляет доход или расход."""

    print("\nДобавление операции")

    amount = input_amount()
    category = input_category()

    created_at = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO operations (
                type, amount_kopecks, category, created_at
            )
            VALUES (?, ?, ?, ?)
        """, (operation_type, amount, category, created_at))

    print("\nОперация успешно добавлена!")


# ==================================================
# ПОЛУЧЕНИЕ ОПЕРАЦИЙ
# ==================================================

def get_operations(operation_type=None, category=None):
    """Получает операции с возможностью фильтрации."""

    query = """
        SELECT id, type, amount_kopecks, category, created_at
        FROM operations
        WHERE 1=1
    """

    parameters = []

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


# ==================================================
# ИСТОРИЯ ОПЕРАЦИЙ
# ==================================================

def show_operations(operations):
    """Выводит список операций."""

    if not operations:
        print("\nОперации не найдены.")
        return

    print("\n" + "=" * 75)
    print("ИСТОРИЯ ОПЕРАЦИЙ")
    print("=" * 75)

    for operation in operations:
        sign = "+" if operation["type"] == "income" else "-"

        date = datetime.fromisoformat(
            operation["created_at"]
        ).strftime("%d.%m.%Y %H:%M")

        print(
            f"ID: {operation['id']} | "
            f"{date} | "
            f"{sign} {format_money(operation['amount_kopecks'])} | "
            f"{operation['category']}"
        )

    print("=" * 75)


# ==================================================
# ФИНАНСОВЫЙ БАЛАНС
# ==================================================

def calculate_balance(operations):
    """Рассчитывает доходы, расходы и баланс."""

    income = 0
    expense = 0

    for operation in operations:
        if operation["type"] == "income":
            income += operation["amount_kopecks"]
        elif operation["type"] == "expense":
            expense += operation["amount_kopecks"]

    balance = income - expense

    return income, expense, balance


def show_balance():
    """Показывает финансовую сводку."""

    operations = get_operations()

    income, expense, balance = calculate_balance(operations)

    print("\n========== ФИНАНСОВАЯ СВОДКА ==========")
    print(f"Общий доход:   {format_money(income)}")
    print(f"Общий расход:  {format_money(expense)}")
    print("---------------------------------------")
    print(f"Текущий баланс: {format_money(balance)}")
    print("=======================================")


# ==================================================
# ФИЛЬТРАЦИЯ
# ==================================================

def filter_operations():
    """Фильтрует операции по типу и категории."""

    print("\nФИЛЬТРАЦИЯ")
    print("1. Все операции")
    print("2. Только доходы")
    print("3. Только расходы")
    print("4. По категории")

    choice = input("Выбери фильтр: ").strip()

    if choice == "1":
        operations = get_operations()

    elif choice == "2":
        operations = get_operations(operation_type="income")

    elif choice == "3":
        operations = get_operations(operation_type="expense")

    elif choice == "4":
        category = input_category()
        operations = get_operations(category=category)

    else:
        print("Неверная команда.")
        return

    show_operations(operations)


# ==================================================
# РЕДАКТИРОВАНИЕ ОПЕРАЦИЙ
# ==================================================

def edit_operation():
    """Редактирует существующую операцию."""

    show_operations(get_operations())

    try:
        operation_id = int(input("\nID операции для редактирования: "))
    except ValueError:
        print("ID должен быть целым числом.")
        return

    with get_connection() as connection:
        operation = connection.execute(
            "SELECT * FROM operations WHERE id = ?",
            (operation_id,)
        ).fetchone()

    if not operation:
        print("Операция не найдена.")
        return

    print("\nЧто изменить?")
    print("1. Тип операции")
    print("2. Сумму")
    print("3. Категорию")

    choice = input("Выбери действие: ").strip()

    if choice == "1":
        print("1. Доход")
        print("2. Расход")

        operation_type = input("Новый тип: ").strip()

        if operation_type == "1":
            new_type = "income"
        elif operation_type == "2":
            new_type = "expense"
        else:
            print("Неверный тип.")
            return

        field = "type"
        value = new_type

    elif choice == "2":
        field = "amount_kopecks"
        value = input_amount()

    elif choice == "3":
        field = "category"
        value = input_category()

    else:
        print("Неверная команда.")
        return

    with get_connection() as connection:
        connection.execute(
            f"UPDATE operations SET {field} = ? WHERE id = ?",
            (value, operation_id)
        )

    print("Операция успешно изменена!")


# ==================================================
# УДАЛЕНИЕ ОПЕРАЦИЙ
# ==================================================

def delete_operation():
    """Удаляет операцию после подтверждения."""

    show_operations(get_operations())

    try:
        operation_id = int(input("\nID операции для удаления: "))
    except ValueError:
        print("ID должен быть целым числом.")
        return

    with get_connection() as connection:
        operation = connection.execute(
            "SELECT * FROM operations WHERE id = ?",
            (operation_id,)
        ).fetchone()

        if not operation:
            print("Операция не найдена.")
            return

        confirmation = input(
            f"Удалить операцию №{operation_id}? (да/нет): "
        ).strip().lower()

        if confirmation not in ("да", "д", "yes", "y"):
            print("Удаление отменено.")
            return

        connection.execute(
            "DELETE FROM operations WHERE id = ?",
            (operation_id,)
        )

    print("Операция удалена.")


# ==================================================
# СТАТИСТИКА ПО КАТЕГОРИЯМ
# ==================================================

def show_statistics():
    """Показывает расходы по категориям."""

    with get_connection() as connection:
        statistics = connection.execute("""
            SELECT category, SUM(amount_kopecks) AS total
            FROM operations
            WHERE type = 'expense'
            GROUP BY category
            ORDER BY total DESC
        """).fetchall()

    print("\n========== РАСХОДЫ ПО КАТЕГОРИЯМ ==========")

    if not statistics:
        print("Расходов пока нет.")
        return

    for item in statistics:
        print(
            f"{item['category']}: "
            f"{format_money(item['total'])}"
        )

    print("===========================================")


# ==================================================
# ГЛАВНОЕ МЕНЮ
# ==================================================

def show_menu():
    print("\n========== FINBOT ==========")
    print("1. Добавить доход")
    print("2. Добавить расход")
    print("3. История операций")
    print("4. Финансовая сводка")
    print("5. Фильтрация операций")
    print("6. Редактировать операцию")
    print("7. Удалить операцию")
    print("8. Статистика по категориям")
    print("0. Выход")
    print("============================")


def main():
    init_db()

    print("\nFinBot запущен!")

    while True:
        show_menu()

        choice = input("Выбери действие: ").strip()

        if choice == "1":
            add_operation("income")

        elif choice == "2":
            add_operation("expense")

        elif choice == "3":
            show_operations(get_operations())

        elif choice == "4":
            show_balance()

        elif choice == "5":
            filter_operations()

        elif choice == "6":
            edit_operation()

        elif choice == "7":
            delete_operation()

        elif choice == "8":
            show_statistics()

        elif choice == "0":
            print("\nFinBot завершает работу. До встречи!")
            break

        else:
            print("Неизвестная команда. Попробуй ещё раз.")


# ==================================================
# ЗАПУСК ПРОГРАММЫ
# ==================================================

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nРабота FinBot прервана пользователем.")
