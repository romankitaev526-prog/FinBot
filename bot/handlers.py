
from datetime import datetime
from decimal import Decimal, InvalidOperation

from aiogram import Router, F
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardRemove,
)

from services.finance import (
    get_operations,
    get_operation,
    update_operation,
    calculate_balance,
    format_money,
    add_operation,
)

from services.translations import get_text, get_category_text
from database.db import (
    get_connection,
    get_user_language,
    set_user_language,
)

router = Router()


class AddOperation(StatesGroup):
    waiting_for_type = State()
    waiting_for_amount = State()
    waiting_for_category = State()
    waiting_for_custom_category = State()


class CategoryManagement(StatesGroup):
    waiting_for_type = State()
    waiting_for_name = State()


class EditOperation(StatesGroup):
    waiting_for_amount = State()
    waiting_for_category = State()


DEFAULT_CATEGORIES = {
    "income": [
        "Зарплата",
        "Премия",
        "Подарок",
        "Другое",
    ],
    "expense": [
        "Продукты",
        "Транспорт",
        "Развлечения",
        "Алкоголь",
        "Здоровье",
        "Одежда",
        "Коммунальные услуги",
        "Другое",
    ],
}


CATEGORY_LABELS = {
    "ru": {
        "Зарплата": "Зарплата",
        "Премия": "Премия",
        "Подарок": "Подарок",
        "Продукты": "Продукты",
        "Транспорт": "Транспорт",
        "Развлечения": "Развлечения",
        "Алкоголь": "Алкоголь",
        "Здоровье": "Здоровье",
        "Одежда": "Одежда",
        "Коммунальные услуги": "Коммунальные услуги",
        "Другое": "Другое",
        "➕ Добавить категорию": "➕ Добавить категорию",
        "❌ Отмена": "❌ Отмена",
    },
    "en": {
        "Зарплата": "Salary",
        "Премия": "Bonus",
        "Подарок": "Gift",
        "Продукты": "Groceries",
        "Транспорт": "Transport",
        "Развлечения": "Entertainment",
        "Алкоголь": "Alcohol",
        "Здоровье": "Health",
        "Одежда": "Clothing",
        "Коммунальные услуги": "Utilities",
        "Другое": "Other",
        "➕ Добавить категорию": "➕ Add category",
        "❌ Отмена": "❌ Cancel",
    },
}


def category_label(language, category):
    # Исправляем старую опечатку только при отображении.
    if category == "Продкуты":
        category = "Продукты"

    return CATEGORY_LABELS.get(
        language,
        CATEGORY_LABELS["ru"]
    ).get(category, get_category_text(language, category))


def add_type_keyboard(language):
    if language == "en":
        income_text = "💰 Income"
        expense_text = "💸 Expense"
        cancel_text = "❌ Cancel"
    else:
        income_text = "💰 Доход"
        expense_text = "💸 Расход"
        cancel_text = "❌ Отмена"

    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=income_text),
                KeyboardButton(text=expense_text),
            ],
            [KeyboardButton(text=cancel_text)],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def cancel_keyboard(language):
    text = "❌ Cancel" if language == "en" else "❌ Отмена"

    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text=text)]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


def ensure_category_active_column(connection):
    columns = connection.execute(
        "PRAGMA table_info(categories)"
    ).fetchall()

    column_names = [column["name"] for column in columns]

    if "is_active" not in column_names:
        connection.execute(
            "ALTER TABLE categories "
            "ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1"
        )


def get_categories(telegram_id, operation_type):
    with get_connection() as connection:
        ensure_category_active_column(connection)

        # Добавляем стандартные категории пользователя.
        for category in DEFAULT_CATEGORIES[operation_type]:
            connection.execute(
                """
                INSERT OR IGNORE INTO categories (
                    telegram_id, type, name
                )
                VALUES (?, ?, ?)
                """,
                (telegram_id, operation_type, category)
            )

        # Добавляем категории из старых операций.
        old_categories = connection.execute(
            """
            SELECT DISTINCT category
            FROM operations
            WHERE telegram_id = ? AND type = ?
            """,
            (telegram_id, operation_type)
        ).fetchall()

        for row in old_categories:
            connection.execute(
                """
                INSERT OR IGNORE INTO categories (
                    telegram_id, type, name
                )
                VALUES (?, ?, ?)
                """,
                (telegram_id, operation_type, row["category"])
            )

        return connection.execute(
            """
            SELECT id, name
            FROM categories
            WHERE telegram_id = ?
              AND type = ?
              AND is_active = 1
            ORDER BY id
            """,
            (telegram_id, operation_type)
        ).fetchall()


def category_keyboard(categories, language):
    buttons = []

    for category in categories:
        buttons.append([
            InlineKeyboardButton(
                text=category_label(language, category["name"]),
                callback_data=f"category:{category['id']}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text=category_label(language, "➕ Добавить категорию"),
            callback_data="category:new"
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text=category_label(language, "❌ Отмена"),
            callback_data="category:cancel"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def finish_operation_keyboard(language):
    return ReplyKeyboardRemove()


def save_user_operation(telegram_id, operation_type, amount, category):
    return add_operation(
        operation_type,
        amount,
        category,
        telegram_id=telegram_id,
    )


# --------------------------------------------------
# Основные команды
# --------------------------------------------------

@router.message(Command("start", "старт"))
async def start_handler(message: Message):
    language = get_user_language(message.from_user.id)

    await message.answer(get_text(language, "start"))


@router.message(Command("balance", "баланс"))
async def balance_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    operations = get_operations(telegram_id=telegram_id)
    income, expense, balance = calculate_balance(operations)

    await message.answer(
        f"{get_text(language, 'balance_title')}\n\n"
        f"{get_text(language, 'income')}: {format_money(income)}\n"
        f"{get_text(language, 'expense')}: {format_money(expense)}\n"
        f"{get_text(language, 'current_balance')}: {format_money(balance)}"
    )


@router.message(Command("history", "история"))
async def history_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    operations = get_operations(
        telegram_id=telegram_id
    )[:10]

    if not operations:
        await message.answer(get_text(language, "empty_history"))
        return

    lines = [get_text(language, "history_title") + "\n"]
    buttons = []

    for operation in operations:
        sign = "+" if operation["type"] == "income" else "-"

        date = datetime.fromisoformat(
            operation["created_at"]
        ).strftime("%d.%m.%Y %H:%M")

        lines.append(
            f"{date}\n"
            f"{sign}{format_money(operation['amount_kopecks'])}\n"
            f"{get_text(language, 'category')}: "
            f"{get_category_text(language, operation['category'])}\n"
        )

        buttons.append([
            InlineKeyboardButton(
                text=(
                    f"✏️ Редактировать #{operation['id']}"
                    if language == "ru"
                    else f"✏️ Edit #{operation['id']}"
                ),
                callback_data=f"operation_edit:open:{operation['id']}"
            )
        ])

    await message.answer(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )


# --------------------------------------------------
# Редактирование финансовых операций
# --------------------------------------------------

def operation_edit_keyboard(operation_id, language):
    if language == "ru":
        amount_text = "💰 Изменить сумму"
        category_text = "📂 Изменить категорию"
        cancel_text = "❌ Отмена"
    else:
        amount_text = "💰 Change amount"
        category_text = "📂 Change category"
        cancel_text = "❌ Cancel"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=amount_text,
                    callback_data=f"operation_edit:field:{operation_id}:amount"
                )
            ],
            [
                InlineKeyboardButton(
                    text=category_text,
                    callback_data=f"operation_edit:field:{operation_id}:category"
                )
            ],
            [
                InlineKeyboardButton(
                    text=cancel_text,
                    callback_data="operation_edit:cancel"
                )
            ]
        ]
    )


@router.callback_query(F.data.startswith("operation_edit:open:"))
async def open_operation_edit(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        operation_id = int(callback.data.rsplit(":", 1)[1])
    except ValueError:
        await callback.answer()
        return

    operation = get_operation(
        operation_id,
        telegram_id=telegram_id
    )

    if not operation:
        await callback.answer(
            "Операция не найдена."
            if language == "ru"
            else "Transaction not found.",
            show_alert=True
        )
        return

    sign = "+" if operation["type"] == "income" else "-"

    await state.clear()

    await callback.message.edit_text(
        (
            f"Редактирование операции #{operation_id}\n\n"
            f"Сумма: {sign}{format_money(operation['amount_kopecks'])}\n"
            f"Категория: {category_label(language, operation['category'])}\n\n"
            "Что хочешь изменить?"
            if language == "ru"
            else
            f"Editing transaction #{operation_id}\n\n"
            f"Amount: {sign}{format_money(operation['amount_kopecks'])}\n"
            f"Category: {category_label(language, operation['category'])}\n\n"
            "What would you like to change?"
        ),
        reply_markup=operation_edit_keyboard(operation_id, language)
    )

    await callback.answer()


@router.callback_query(F.data.startswith("operation_edit:field:"))
async def choose_operation_edit_field(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    parts = callback.data.split(":")

    try:
        operation_id = int(parts[2])
        field = parts[3]
    except (ValueError, IndexError):
        await callback.answer()
        return

    operation = get_operation(
        operation_id,
        telegram_id=telegram_id
    )

    if not operation or field not in ("amount", "category"):
        await callback.answer(
            "Операция не найдена."
            if language == "ru"
            else "Transaction not found.",
            show_alert=True
        )
        return

    await state.update_data(operation_id=operation_id)

    if field == "amount":
        await state.set_state(EditOperation.waiting_for_amount)

        await callback.message.edit_text(
            (
                f"Введи новую сумму для операции #{operation_id}.\n"
                "Например: 1500 или 250.50"
                if language == "ru"
                else
                f"Enter the new amount for transaction #{operation_id}.\n"
                "For example: 1500 or 250.50"
            ),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="❌ Отмена" if language == "ru" else "❌ Cancel",
                            callback_data="operation_edit:cancel"
                        )
                    ]
                ]
            )
        )

    else:
        categories = get_categories(
            telegram_id,
            operation["type"]
        )

        if not categories:
            await callback.answer(
                "Нет доступных категорий."
                if language == "ru"
                else "No available categories.",
                show_alert=True
            )
            return

        await state.set_state(EditOperation.waiting_for_category)

        buttons = []

        for category in categories:
            buttons.append([
                InlineKeyboardButton(
                    text=category_label(language, category["name"]),
                    callback_data=(
                        f"operation_edit:category:"
                        f"{operation_id}:{category['id']}"
                    )
                )
            ])

        buttons.append([
            InlineKeyboardButton(
                text="❌ Отмена" if language == "ru" else "❌ Cancel",
                callback_data="operation_edit:cancel"
            )
        ])

        await callback.message.edit_text(
            "Выбери новую категорию:"
            if language == "ru"
            else "Choose a new category:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )

    await callback.answer()


@router.message(EditOperation.waiting_for_amount)
async def save_edited_amount(
    message: Message,
    state: FSMContext
):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    try:
        amount = Decimal(message.text.replace(",", "."))
    except (InvalidOperation, AttributeError):
        await message.answer(
            "Введи корректную сумму, например 1500 или 250.50."
            if language == "ru"
            else "Enter a valid amount, for example 1500 or 250.50."
        )
        return

    if not amount.is_finite() or amount <= 0:
        await message.answer(
            "Сумма должна быть больше нуля."
            if language == "ru"
            else "Amount must be greater than zero."
        )
        return

    if amount != amount.quantize(Decimal("0.01")):
        await message.answer(
            "Можно указать не более двух знаков после запятой."
            if language == "ru"
            else "Use no more than two decimal places."
        )
        return

    data = await state.get_data()
    operation_id = data.get("operation_id")

    updated = update_operation(
        operation_id,
        "amount_kopecks",
        int(amount * 100),
        telegram_id=telegram_id
    )

    await state.clear()

    if not updated:
        await message.answer(
            "Не удалось изменить операцию."
            if language == "ru"
            else "Could not update the transaction."
        )
        return

    await message.answer(
        (
            f"Сумма операции #{operation_id} изменена.\n"
            f"Новая сумма: {format_money(int(amount * 100))}"
            if language == "ru"
            else
            f"Transaction #{operation_id} amount updated.\n"
            f"New amount: {format_money(int(amount * 100))}"
        )
    )


@router.callback_query(
    EditOperation.waiting_for_category,
    F.data.startswith("operation_edit:category:")
)
async def save_edited_category(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    parts = callback.data.split(":")

    try:
        operation_id = int(parts[2])
        category_id = int(parts[3])
    except (ValueError, IndexError):
        await callback.answer()
        return

    operation = get_operation(
        operation_id,
        telegram_id=telegram_id
    )

    if not operation:
        await state.clear()
        await callback.answer(
            "Операция не найдена."
            if language == "ru"
            else "Transaction not found.",
            show_alert=True
        )
        return

    with get_connection() as connection:
        ensure_category_active_column(connection)

        category = connection.execute(
            """
            SELECT name
            FROM categories
            WHERE id = ?
              AND telegram_id = ?
              AND type = ?
              AND is_active = 1
            """,
            (
                category_id,
                telegram_id,
                operation["type"]
            )
        ).fetchone()

    if not category:
        await callback.answer(
            "Категория не найдена."
            if language == "ru"
            else "Category not found.",
            show_alert=True
        )
        return

    updated = update_operation(
        operation_id,
        "category",
        category["name"],
        telegram_id=telegram_id
    )

    await state.clear()

    if not updated:
        await callback.answer(
            "Не удалось изменить операцию."
            if language == "ru"
            else "Could not update the transaction.",
            show_alert=True
        )
        return

    await callback.message.edit_text(
        (
            f"Категория операции #{operation_id} изменена.\n"
            f"Новая категория: {category_label(language, category['name'])}"
            if language == "ru"
            else
            f"Transaction #{operation_id} category updated.\n"
            f"New category: {category_label(language, category['name'])}"
        )
    )

    await callback.answer()


@router.callback_query(F.data == "operation_edit:cancel")
async def cancel_operation_edit(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)

    await state.clear()

    await callback.message.edit_text(
        "Редактирование отменено."
        if language == "ru"
        else "Editing cancelled."
    )

    await callback.answer()


# --------------------------------------------------
# Управление категориями
# --------------------------------------------------

def categories_management_keyboard(language, has_custom_categories=True):
    if language == "ru":
        add_text = "➕ Добавить категорию"
        delete_text = "🗑 Удалить категорию"
    else:
        add_text = "➕ Add category"
        delete_text = "🗑 Delete category"

    buttons = [
        [
            InlineKeyboardButton(
                text=add_text,
                callback_data="categories:add"
            )
        ],
        [
            InlineKeyboardButton(
                text=delete_text,
                callback_data="categories:delete"
            )
        ]
    ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def custom_categories(telegram_id):
    result = []

    with get_connection() as connection:
        ensure_category_active_column(connection)

        rows = connection.execute(
            """
            SELECT id, type, name
            FROM categories
            WHERE telegram_id = ? AND is_active = 1
            ORDER BY type, name
            """,
            (telegram_id,)
        ).fetchall()

    for row in rows:
        if row["name"] not in DEFAULT_CATEGORIES[row["type"]]:
            result.append(row)

    return result


@router.message(Command("categories", "категории"))
async def categories_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    income_categories = get_categories(telegram_id, "income")
    expense_categories = get_categories(telegram_id, "expense")
    user_custom_categories = custom_categories(telegram_id)

    if language == "ru":
        income_title = "💰 Категории доходов:"
        expense_title = "💸 Категории расходов:"
        menu_title = "\n\nУправление категориями:"
    else:
        income_title = "💰 Income categories:"
        expense_title = "💸 Expense categories:"
        menu_title = "\n\nManage categories:"

    def format_categories(categories):
        result = []
        seen = set()

        for category in categories:
            name = category_label(language, category["name"])
            normalized_name = name.casefold()

            if normalized_name not in seen:
                seen.add(normalized_name)
                result.append(f"• {name}")

        return "\n".join(result)

    income_list = format_categories(income_categories)
    expense_list = format_categories(expense_categories)

    await message.answer(
        f"{income_title}\n{income_list}\n\n"
        f"{expense_title}\n{expense_list}"
        f"{menu_title}",
        reply_markup=categories_management_keyboard(
            language,
            bool(user_custom_categories)
        )
    )


# Новая команда из меню Telegram.
@router.message(Command("add_category"))
async def add_category_command(message: Message, state: FSMContext):
    language = get_user_language(message.from_user.id)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💰 Доход" if language == "ru" else "💰 Income",
                    callback_data="categories:type:income"
                )
            ],
            [
                InlineKeyboardButton(
                    text="💸 Расход" if language == "ru" else "💸 Expense",
                    callback_data="categories:type:expense"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отмена" if language == "ru" else "❌ Cancel",
                    callback_data="categories:cancel"
                )
            ]
        ]
    )

    await state.set_state(CategoryManagement.waiting_for_type)

    await message.answer(
        "Для какого типа операции добавить категорию?"
        if language == "ru"
        else "For which transaction type should the category be added?",
        reply_markup=keyboard
    )


@router.callback_query(F.data == "categories:add")
async def start_add_category(callback: CallbackQuery, state: FSMContext):
    language = get_user_language(callback.from_user.id)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💰 Доход" if language == "ru" else "💰 Income",
                    callback_data="categories:type:income"
                )
            ],
            [
                InlineKeyboardButton(
                    text="💸 Расход" if language == "ru" else "💸 Expense",
                    callback_data="categories:type:expense"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отмена" if language == "ru" else "❌ Cancel",
                    callback_data="categories:cancel"
                )
            ]
        ]
    )

    await state.set_state(CategoryManagement.waiting_for_type)

    await callback.message.answer(
        "Для какого типа операции добавить категорию?"
        if language == "ru"
        else "For which transaction type should the category be added?",
        reply_markup=keyboard
    )

    await callback.answer()


@router.callback_query(
    CategoryManagement.waiting_for_type,
    F.data.startswith("categories:type:")
)
async def choose_new_category_type(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)
    operation_type = callback.data.rsplit(":", 1)[1]

    if operation_type not in ("income", "expense"):
        await callback.answer()
        return

    await state.update_data(category_type=operation_type)
    await state.set_state(CategoryManagement.waiting_for_name)

    await callback.message.edit_text(
        "Введи название новой категории (до 40 символов):"
        if language == "ru"
        else "Enter the new category name (up to 40 characters):"
    )

    await callback.answer()


@router.callback_query(F.data == "categories:cancel")
async def cancel_category_management(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)

    await state.clear()

    await callback.message.edit_text(
        "Действие отменено."
        if language == "ru"
        else "Action cancelled."
    )

    await callback.answer()


@router.message(CategoryManagement.waiting_for_name)
async def save_new_category(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    category_name = message.text.strip() if message.text else ""

    if not category_name:
        await message.answer(
            "Название категории не может быть пустой."
            if language == "ru"
            else "Category name cannot be empty."
        )
        return

    if len(category_name) > 40:
        await message.answer(
            "Название категории должно быть не длиннее 40 символов."
            if language == "ru"
            else "Category name must be 40 characters or fewer."
        )
        return

    data = await state.get_data()
    operation_type = data["category_type"]

    with get_connection() as connection:
        ensure_category_active_column(connection)

        connection.execute(
            """
            INSERT OR IGNORE INTO categories (
                telegram_id, type, name, is_active
            )
            VALUES (?, ?, ?, 1)
            """,
            (telegram_id, operation_type, category_name)
        )

        # Если категория была удалена ранее — активируем её снова.
        connection.execute(
            """
            UPDATE categories
            SET is_active = 1
            WHERE telegram_id = ? AND type = ? AND name = ?
            """,
            (telegram_id, operation_type, category_name)
        )

    await state.clear()

    await message.answer(
        (
            f"Категория «{category_name}» добавлена."
            if language == "ru"
            else f"Category '{category_name}' has been added."
        )
        + (
            "\nИспользуй /categories, чтобы посмотреть список."
            if language == "ru"
            else "\nUse /categories to view the list."
        )
    )


@router.callback_query(F.data == "categories:delete")
async def show_categories_to_delete(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    categories = custom_categories(telegram_id)

    if not categories:
        await callback.answer(
            "Нет пользовательских категорий для удаления."
            if language == "ru"
            else "There are no custom categories to delete.",
            show_alert=True
        )
        return

    buttons = []

    for category in categories:
        if language == "ru":
            type_label = (
                "Доход"
                if category["type"] == "income"
                else "Расход"
            )
        else:
            type_label = (
                "Income"
                if category["type"] == "income"
                else "Expense"
            )

        buttons.append([
            InlineKeyboardButton(
                text=(
                    f"{type_label}: "
                    f"{category_label(language, category['name'])}"
                ),
                callback_data=f"categories:remove:{category['id']}"
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="❌ Отмена" if language == "ru" else "❌ Cancel",
            callback_data="categories:cancel"
        )
    ])

    await callback.message.answer(
        "Выбери категорию для удаления. История операций сохранится:"
        if language == "ru"
        else "Choose a category to delete. Transaction history will be preserved:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
    )

    await callback.answer()


@router.callback_query(F.data.startswith("categories:remove:"))
async def remove_custom_category(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        category_id = int(callback.data.rsplit(":", 1)[1])
    except ValueError:
        await callback.answer()
        return

    with get_connection() as connection:
        ensure_category_active_column(connection)

        category = connection.execute(
            """
            SELECT id, type, name
            FROM categories
            WHERE id = ? AND telegram_id = ? AND is_active = 1
            """,
            (category_id, telegram_id)
        ).fetchone()

        if not category or category["name"] in DEFAULT_CATEGORIES.get(
            category["type"], []
        ):
            await callback.answer(
                "Категория не найдена или её нельзя удалить."
                if language == "ru"
                else "Category not found or cannot be deleted.",
                show_alert=True
            )
            return

        # Не удаляем строку из базы, а помечаем категорию неактивной.
        # Старые операции остаются в истории.
        connection.execute(
            """
            UPDATE categories
            SET is_active = 0
            WHERE id = ? AND telegram_id = ?
            """,
            (category_id, telegram_id)
        )

    await callback.message.edit_text(
        (
            f"Категория «{category_label(language, category['name'])}» удалена. "
            "Старые операции сохранены."
            if language == "ru"
            else f"Category '{category_label(language, category['name'])}' deleted. "
            "Previous transactions were preserved."
        )
    )

    await callback.answer()


# --------------------------------------------------
# Добавление финансовых операций
# --------------------------------------------------

@router.message(Command("add", "добавить"))
async def add_handler(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    parts = message.text.split(maxsplit=3)

    if len(parts) == 1:
        await state.set_state(AddOperation.waiting_for_type)

        await message.answer(
            "Выбери тип операции:" if language == "ru"
            else "Choose transaction type:",
            reply_markup=add_type_keyboard(language)
        )
        return

    if len(parts) < 4:
        await message.answer(get_text(language, "invalid_format"))
        return

    operation_type = parts[1].lower()

    if operation_type not in ("income", "expense"):
        await message.answer(get_text(language, "invalid_type"))
        return

    try:
        amount = Decimal(parts[2].replace(",", "."))

        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation

        if amount != amount.quantize(Decimal("0.01")):
            raise InvalidOperation

        amount_kopecks = int(amount * 100)

        operation_id = save_user_operation(
            telegram_id,
            operation_type,
            amount_kopecks,
            parts[3].strip(),
        )

    except (InvalidOperation, ValueError):
        await message.answer(get_text(language, "positive_amount"))
        return

    await message.answer(
        f"{get_text(language, 'add_success')}\n"
        f"{get_text(language, 'operation_id')}: {operation_id}\n"
        f"{get_text(language, 'amount')}: {format_money(amount_kopecks)}\n"
        f"{get_text(language, 'category')}: "
        f"{get_category_text(language, parts[3].strip())}"
    )


@router.message(
    AddOperation.waiting_for_type,
    F.text.in_(["💰 Доход", "💰 Income"])
)
async def choose_income(message: Message, state: FSMContext):
    language = get_user_language(message.from_user.id)

    await state.update_data(operation_type="income")
    await state.set_state(AddOperation.waiting_for_amount)

    await message.answer(
        "Введи сумму дохода:" if language == "ru"
        else "Enter income amount:",
        reply_markup=cancel_keyboard(language)
    )


@router.message(
    AddOperation.waiting_for_type,
    F.text.in_(["💸 Расход", "💸 Expense"])
)
async def choose_expense(message: Message, state: FSMContext):
    language = get_user_language(message.from_user.id)

    await state.update_data(operation_type="expense")
    await state.set_state(AddOperation.waiting_for_amount)

    await message.answer(
        "Введи сумму расхода:" if language == "ru"
        else "Enter expense amount:",
        reply_markup=cancel_keyboard(language)
    )


@router.message(AddOperation.waiting_for_amount)
async def enter_amount(message: Message, state: FSMContext):
    language = get_user_language(message.from_user.id)

    try:
        amount = Decimal(message.text.replace(",", "."))
    except (InvalidOperation, AttributeError):
        await message.answer(
            "Введи корректную сумму, например 1500 или 250.50."
            if language == "ru"
            else "Enter a valid amount, for example 1500 or 250.50."
        )
        return

    if not amount.is_finite() or amount <= 0:
        await message.answer(
            "Сумма должна быть больше нуля."
            if language == "ru"
            else "Amount must be greater than zero."
        )
        return

    if amount != amount.quantize(Decimal("0.01")):
        await message.answer(
            "Можно указать не более двух знаков после запятой."
            if language == "ru"
            else "Use no more than two decimal places."
        )
        return

    await state.update_data(amount_kopecks=int(amount * 100))

    data = await state.get_data()

    categories = get_categories(
        message.from_user.id,
        data["operation_type"]
    )

    await state.set_state(AddOperation.waiting_for_category)

    await message.answer(
        "Выбери категорию:" if language == "ru"
        else "Choose a category:",
        reply_markup=ReplyKeyboardRemove()
    )

    await message.answer(
        "Категории:" if language == "ru" else "Categories:",
        reply_markup=category_keyboard(categories, language)
    )


@router.callback_query(
    AddOperation.waiting_for_category,
    F.data.startswith("category:")
)
async def choose_category_callback(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    action = callback.data.split(":", 1)[1]

    if action == "cancel":
        await state.clear()

        await callback.message.edit_text(
            "Добавление операции отменено."
            if language == "ru"
            else "Transaction cancelled."
        )

        await callback.answer()
        return

    if action == "new":
        await state.set_state(AddOperation.waiting_for_custom_category)

        await callback.message.edit_text(
            "Введи название новой категории:"
            if language == "ru"
            else "Enter the new category name:"
        )

        await callback.answer()
        return

    try:
        category_id = int(action)
    except ValueError:
        await callback.answer()
        return

    with get_connection() as connection:
        category = connection.execute(
            """
            SELECT name
            FROM categories
            WHERE id = ?
              AND telegram_id = ?
              AND is_active = 1
            """,
            (category_id, telegram_id)
        ).fetchone()

    if not category:
        await callback.answer(
            "Категория не найдена.",
            show_alert=True
        )
        return

    data = await state.get_data()

    operation_id = save_user_operation(
        telegram_id,
        data["operation_type"],
        data["amount_kopecks"],
        category["name"],
    )

    await state.clear()

    await callback.message.edit_text(
        f"{get_text(language, 'add_success')}\n"
        f"{get_text(language, 'operation_id')}: {operation_id}\n"
        f"{get_text(language, 'amount')}: "
        f"{format_money(data['amount_kopecks'])}\n"
        f"{get_text(language, 'category')}: "
        f"{category_label(language, category['name'])}"
    )

    await callback.answer()


@router.message(AddOperation.waiting_for_custom_category)
async def enter_custom_category(
    message: Message,
    state: FSMContext
):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    category_name = message.text.strip() if message.text else ""

    if not category_name:
        await message.answer(
            "Название категории не может быть пустым."
            if language == "ru"
            else "Category name cannot be empty."
        )
        return

    if len(category_name) > 40:
        await message.answer(
            "Название категории должно быть не длиннее 40 символов."
            if language == "ru"
            else "Category name must be 40 characters or fewer."
        )
        return

    data = await state.get_data()
    operation_type = data["operation_type"]

    with get_connection() as connection:
        ensure_category_active_column(connection)

        connection.execute(
            """
            INSERT OR IGNORE INTO categories (
                telegram_id, type, name, is_active
            )
            VALUES (?, ?, ?, 1)
            """,
            (telegram_id, operation_type, category_name)
        )

        connection.execute(
            """
            UPDATE categories
            SET is_active = 1
            WHERE telegram_id = ? AND type = ? AND name = ?
            """,
            (telegram_id, operation_type, category_name)
        )

        category = connection.execute(
            """
            SELECT name
            FROM categories
            WHERE telegram_id = ? AND type = ? AND name = ?
            """,
            (telegram_id, operation_type, category_name)
        ).fetchone()

    operation_id = save_user_operation(
        telegram_id,
        operation_type,
        data["amount_kopecks"],
        category["name"],
    )

    await state.clear()

    await message.answer(
        f"{get_text(language, 'add_success')}\n"
        f"{get_text(language, 'operation_id')}: {operation_id}\n"
        f"{get_text(language, 'amount')}: "
        f"{format_money(data['amount_kopecks'])}\n"
        f"{get_text(language, 'category')}: "
        f"{get_category_text(language, category['name'])}",
        reply_markup=ReplyKeyboardRemove()
    )


@router.message(
    AddOperation.waiting_for_type,
    F.text.in_(["❌ Отмена", "❌ Cancel"])
)
@router.message(
    AddOperation.waiting_for_amount,
    F.text.in_(["❌ Отмена", "❌ Cancel"])
)
async def cancel_add(message: Message, state: FSMContext):
    language = get_user_language(message.from_user.id)

    await state.clear()

    await message.answer(
        "Добавление операции отменено."
        if language == "ru"
        else "Transaction cancelled.",
        reply_markup=ReplyKeyboardRemove()
    )


# --------------------------------------------------
# Переключение языка
# --------------------------------------------------

@router.message(Command("language", "язык"))
async def language_handler(message: Message):
    language = get_user_language(message.from_user.id)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🇷🇺 Русский",
                    callback_data="language:ru"
                ),
                InlineKeyboardButton(
                    text="🇬🇧 English",
                    callback_data="language:en"
                )
            ]
        ]
    )

    await message.answer(
        get_text(language, "language_prompt"),
        reply_markup=keyboard
    )


@router.callback_query(F.data.startswith("language:"))
async def language_callback(callback: CallbackQuery):
    language = callback.data.split(":")[1]

    if language not in ("ru", "en"):
        await callback.answer()
        return

    set_user_language(callback.from_user.id, language)

    await callback.message.edit_text(
        get_text(language, "language_changed")
    )

    await callback.answer()
