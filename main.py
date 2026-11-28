
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from database.db import init_db
from services.finance import (
    add_operation as save_operation,
    get_operations,
    get_operation,
    update_operation,
    delete_operation as remove_operation,
    calculate_balance,
    get_expense_statistics,
    format_money,
)


# ==================================================
# ВВОД ДАННЫХ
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
            print(
                "Ошибка! Введи корректную сумму, "
                "например 1500 или 1500.50."
            )


def input_category():
    """Запрашивает категорию операции."""

    while True:
        category = input("Категория: ").strip()

        if category:
            return category

        print("Категория не может быть пустой.")


# ==================================================
# ДОБАВЛЕНИЕ ОПЕРАЦИИ
# ==================================================

def add_operation(operation_type):
    """Добавляет доход или расход."""

    print("\nДобавление операции")

    amount = input_amount()
    category = input_category()

    save_operation(operation_type, amount, category)

    print("\nОперация успешно добавлена!")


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
# ФИНАНСОВАЯ СВОДКА
# ==================================================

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
# РЕДАКТИРОВАНИЕ ОПЕРАЦИИ
# ==================================================

def edit_operation():
    """Редактирует существующую операцию."""

    show_operations(get_operations())

    try:
        operation_id = int(
            input("\nID операции для редактирования: ")
        )
    except ValueError:
        print("ID должен быть целым числом.")
        return

    operation = get_operation(operation_id)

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
            field = "type"
            value = "income"

        elif operation_type == "2":
            field = "type"
            value = "expense"

        else:
            print("Неверный тип.")
            return

    elif choice == "2":
        field = "amount_kopecks"
        value = input_amount()

    elif choice == "3":
        field = "category"
        value = input_category()

    else:
        print("Неверная команда.")
        return

    update_operation(operation_id, field, value)

    print("Операция успешно изменена!")


# ==================================================
# УДАЛЕНИЕ ОПЕРАЦИИ
# ==================================================

def delete_operation():
    """Удаляет операцию после подтверждения."""

    show_operations(get_operations())

    try:
        operation_id = int(
            input("\nID операции для удаления: ")
        )
    except ValueError:
        print("ID должен быть целым числом.")
        return

    operation = get_operation(operation_id)

    if not operation:
        print("Операция не найдена.")
        return

    confirmation = input(
        f"Удалить операцию №{operation_id}? (да/нет): "
    ).strip().lower()

    if confirmation not in ("да", "д", "yes", "y"):
        print("Удаление отменено.")
        return

    remove_operation(operation_id)

    print("Операция удалена.")


# ==================================================
# СТАТИСТИКА ПО КАТЕГОРИЯМ
# ==================================================

def show_statistics():
    """Показывает расходы по категориям."""

    statistics = get_expense_statistics()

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
