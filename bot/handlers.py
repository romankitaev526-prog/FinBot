import calendar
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
)
from aiogram.exceptions import TelegramBadRequest

from services.finance import (
    get_operations,
    get_operation,
    update_operation,
    calculate_balance,
    format_money,
    add_operation,
    get_monthly_statistics,
    delete_month_operations,
)

from services.translations import get_text, get_category_text

from database.db import (
    get_connection,
    get_user_language,
    set_user_language,
    save_menu_message,
    get_menu_message,
)

router = Router()


# --------------------------------------------------
# Состояния
# --------------------------------------------------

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


# --------------------------------------------------
# Категории и переводы
# --------------------------------------------------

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


MONTHS = {
    "ru": [
        "Январь", "Февраль", "Март", "Апрель",
        "Май", "Июнь", "Июль", "Август",
        "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
    ],
    "en": [
        "January", "February", "March", "April",
        "May", "June", "July", "August",
        "September", "October", "November", "December",
    ],
}


# --------------------------------------------------
# Общие функции
# --------------------------------------------------

def category_label(language, category):
    if category == "Продкуты":
        category = "Продукты"

    return CATEGORY_LABELS.get(
        language,
        CATEGORY_LABELS["ru"]
    ).get(category, get_category_text(language, category))


def format_operation_text(operation, language):
    sign = "+" if operation["type"] == "income" else "-"

    date = datetime.fromisoformat(
        operation["created_at"]
    ).strftime("%d.%m.%Y %H:%M")

    return (
        f"{date}\n"
        f"{sign}{format_money(operation['amount_kopecks'])}\n"
        f"{get_text(language, 'category')}: "
        f"{category_label(language, operation['category'])}"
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


def save_user_operation(telegram_id, operation_type, amount, category):
    return add_operation(
        operation_type,
        amount,
        category,
        telegram_id=telegram_id,
    )


async def delete_user_message(message):
    """
    Удаляет сообщение пользователя после обработки.

    Если Telegram не разрешает удаление, просто продолжаем работу.
    """
    try:
        await message.delete()
    except TelegramBadRequest:
        pass


async def edit_screen(
    bot,
    telegram_id,
    chat_id,
    text,
    reply_markup=None,
    source_message=None,
):
    """
    Обновляет сохранённое сообщение главного интерфейса.

    Если сообщение ещё не сохранено или уже недоступно,
    создаёт новое и сохраняет его идентификаторы.
    """

    message_id = None

    if source_message is not None:
        message_id = source_message.message_id
        chat_id = source_message.chat.id

    else:
        saved_message = get_menu_message(telegram_id)

        if saved_message:
            saved_chat_id, message_id = saved_message
            chat_id = saved_chat_id

    if message_id is not None:
        try:
            print(
                f"DEBUG: редактируем "
                f"chat_id={chat_id}, message_id={message_id}"
            )

            await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=reply_markup,
            )

            print("DEBUG: сообщение успешно отредактировано")

            save_menu_message(
                telegram_id,
                chat_id,
                message_id
            )

            return

        except TelegramBadRequest as error:
            if "message is not modified" in str(error).lower():
                print("DEBUG: сообщение уже содержит актуальный текст")

                save_menu_message(
                    telegram_id,
                    chat_id,
                    message_id
                )

                return

            print(f"DEBUG: не удалось отредактировать сообщение: {error}")
            print("DEBUG: отправляем новое сообщение")

    new_message = await bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=reply_markup,
    )

    save_menu_message(
        telegram_id,
        new_message.chat.id,
        new_message.message_id
    )

    print(
        f"DEBUG: новое меню отправлено, "
        f"message_id={new_message.message_id}"
    )


async def edit_current_screen(callback, text, reply_markup=None):
    """
    Обновляет экран, с которого пользователь нажал кнопку.
    """
    telegram_id = callback.from_user.id

    await edit_screen(
        bot=callback.bot,
        telegram_id=telegram_id,
        chat_id=callback.message.chat.id,
        text=text,
        reply_markup=reply_markup,
        source_message=callback.message,
    )


# --------------------------------------------------

# --------------------------------------------------
# Глобальная отмена операций
# --------------------------------------------------
@router.message(Command("cancel", "отмена"))
async def global_cancel(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)
    await state.clear()
    await delete_user_message(message)
    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )
    await message.answer(
        "❌ Операция отменена." if language == "ru" else "❌ Operation cancelled."
    )


# --------------------------------------------------
# Глобальная отмена операций
# --------------------------------------------------
@router.message(Command("cancel", "отмена"))
async def global_cancel(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)
    await state.clear()
    await delete_user_message(message)
    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )
    await message.answer(
        "❌ Операция отменена." if language == "ru" else "❌ Operation cancelled."
    )

# Главное меню
# --------------------------------------------------

def main_menu_keyboard(language):
    if language == "ru":
        balance_text = "💰 Баланс"
        history_text = "📅 История"
        statistics_text = "📊 Статистика"
        add_text = "➕ Добавить операцию"
        categories_text = "📂 Категории"
        settings_text = "⚙️ Настройки"
    else:
        balance_text = "💰 Balance"
        history_text = "📅 History"
        statistics_text = "📊 Statistics"
        add_text = "➕ Add transaction"
        categories_text = "📂 Categories"
        settings_text = "⚙️ Settings"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=balance_text,
                    callback_data="menu:balance"
                ),
                InlineKeyboardButton(
                    text=history_text,
                    callback_data="menu:history"
                ),
            ],
            [
                InlineKeyboardButton(
                    text=statistics_text,
                    callback_data="menu:statistics"
                )
            ],
            [
                InlineKeyboardButton(
                    text=add_text,
                    callback_data="menu:add"
                )
            ],
            [
                InlineKeyboardButton(
                    text=categories_text,
                    callback_data="menu:categories"
                ),
                InlineKeyboardButton(
                    text=settings_text,
                    callback_data="menu:settings"
                ),
            ],
        ]
    )


def home_keyboard(language):
    text = "🏠 Главное меню" if language == "ru" else "🏠 Main menu"

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=text,
                    callback_data="menu:home"
                )
            ]
        ]
    )


def build_home_view(telegram_id, language):
    operations = get_operations(telegram_id=telegram_id)

    income, expense, balance = calculate_balance(operations)

    if language == "ru":
        text = (
            "💳 FinBot — финансовый помощник\n\n"
            f"💰 Доходы: {format_money(income)}\n"
            f"💸 Расходы: {format_money(expense)}\n"
            f"📊 Баланс: {format_money(balance)}\n\n"
            "Выбери нужный раздел:"
        )
    else:
        text = (
            "💳 FinBot — financial assistant\n\n"
            f"💰 Income: {format_money(income)}\n"
            f"💸 Expenses: {format_money(expense)}\n"
            f"📊 Balance: {format_money(balance)}\n\n"
            "Choose a section:"
        )

    return text, main_menu_keyboard(language)


async def show_home(
    bot,
    telegram_id,
    chat_id,
    source_message=None,
):
    language = get_user_language(telegram_id)

    text, keyboard = build_home_view(
        telegram_id,
        language
    )

    await edit_screen(
        bot=bot,
        telegram_id=telegram_id,
        chat_id=chat_id,
        text=text,
        reply_markup=keyboard,
        source_message=source_message,
    )


# --------------------------------------------------
# Баланс
# --------------------------------------------------

def build_balance_view(telegram_id, language):
    operations = get_operations(telegram_id=telegram_id)

    income, expense, balance = calculate_balance(operations)

    if language == "ru":
        text = (
            "💰 Текущий баланс\n\n"
            f"Доходы: {format_money(income)}\n"
            f"Расходы: {format_money(expense)}\n"
            f"Остаток: {format_money(balance)}"
        )
    else:
        text = (
            "💰 Current balance\n\n"
            f"Income: {format_money(income)}\n"
            f"Expenses: {format_money(expense)}\n"
            f"Remaining: {format_money(balance)}"
        )

    return text, home_keyboard(language)


def build_statistics_view(telegram_id, language, year, month):
    # Предыдущий месяц
    if month == 1:
        previous_year = year - 1
        previous_month = 12
    else:
        previous_year = year
        previous_month = month - 1

    current = get_monthly_statistics(telegram_id, year, month)
    previous = get_monthly_statistics(
        telegram_id,
        previous_year,
        previous_month
    )

    months_ru = [
        "Январь", "Февраль", "Март", "Апрель",
        "Май", "Июнь", "Июль", "Август",
        "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"
    ]

    months_en = [
        "January", "February", "March", "April",
        "May", "June", "July", "August",
        "September", "October", "November", "December"
    ]

    month_name = (
        months_ru[month - 1]
        if language == "ru"
        else months_en[month - 1]
    )

    def format_change(value):
        sign = "+" if value > 0 else ""
        return f"{sign}{format_money(value)}"

    def format_percent(current_value, previous_value):
        if previous_value == 0:
            if current_value == 0:
                return "0%"
            return "новое" if language == "ru" else "new"

        percent = (
            (current_value - previous_value)
            / abs(previous_value) * 100
        )
        sign = "+" if percent > 0 else ""
        return f"{sign}{percent:.1f}%"

    income_change = current["income"] - previous["income"]
    expense_change = current["expense"] - previous["expense"]
    balance_change = current["balance"] - previous["balance"]

    if language == "ru":
        lines = [
            "📊 Статистика",
            "",
            f"📅 {month_name} {year}",
            "",
            f"🟢 Доходы: {format_money(current['income'])}",
            f"🔴 Расходы: {format_money(current['expense'])}",
            f"💰 Разница: {format_money(current['balance'])}",
            "",
            "📂 Расходы по категориям:"
        ]
    else:
        lines = [
            "📊 Statistics",
            "",
            f"📅 {month_name} {year}",
            "",
            f"🟢 Income: {format_money(current['income'])}",
            f"🔴 Expenses: {format_money(current['expense'])}",
            f"💰 Net: {format_money(current['balance'])}",
            "",
            "📂 Expenses by category:"
        ]

    categories = current["categories"]

    if categories:
        max_category = max(item["total"] for item in categories)

        for item in categories:
            amount = item["total"]
            category = item["category"]

            bar_length = (
                max(1, round(amount / max_category * 10))
                if amount > 0
                else 0
            )
            bar_length = min(bar_length, 10)

            bar = "▰" * bar_length + "▱" * (10 - bar_length)

            lines.append(
                f"{category}: {format_money(amount)}\n"
                f"{bar}"
            )
    else:
        lines.append(
            "Нет расходов" if language == "ru"
            else "No expenses"
        )

    if language == "ru":
        lines.extend([
            "",
            "📈 Сравнение с предыдущим месяцем:",
            (
                f"Доходы: {format_change(income_change)} "
                f"({format_percent(current['income'], previous['income'])})"
            ),
            (
                f"Расходы: {format_change(expense_change)} "
                f"({format_percent(current['expense'], previous['expense'])})"
            ),
            ""
        ])

        if balance_change > 0:
            lines.append(
                f"🟢 Финансовый результат улучшился на "
                f"{format_money(balance_change)}"
            )
        elif balance_change < 0:
            lines.append(
                f"🔴 Финансовый результат ухудшился на "
                f"{format_money(abs(balance_change))}"
            )
        else:
            lines.append("⚪ Финансовый результат не изменился")

    else:
        lines.extend([
            "",
            "📈 Compared with previous month:",
            (
                f"Income: {format_change(income_change)} "
                f"({format_percent(current['income'], previous['income'])})"
            ),
            (
                f"Expenses: {format_change(expense_change)} "
                f"({format_percent(current['expense'], previous['expense'])})"
            ),
            ""
        ])

        if balance_change > 0:
            lines.append(
                f"🟢 Financial result improved by "
                f"{format_money(balance_change)}"
            )
        elif balance_change < 0:
            lines.append(
                f"🔴 Financial result worsened by "
                f"{format_money(abs(balance_change))}"
            )
        else:
            lines.append("⚪ Financial result unchanged")

    # Переключение месяцев
    if month == 1:
        prev_year = year - 1
        prev_month = 12
    else:
        prev_year = year
        prev_month = month - 1

    if month == 12:
        next_year = year + 1
        next_month = 1
    else:
        next_year = year
        next_month = month + 1

    if language == "ru":
        home_text = "🏠 Главное меню"
        clear_text = "🗑 Очистить месяц"
    else:
        home_text = "🏠 Main menu"
        clear_text = "🗑 Clear month"

    keyboard_rows = [
        [
            InlineKeyboardButton(
                text="◀️",
                callback_data=(
                    f"statistics:month:{prev_year}-{prev_month:02d}"
                )
            ),
            InlineKeyboardButton(
                text="▶️",
                callback_data=(
                    f"statistics:month:{next_year}-{next_month:02d}"
                )
            ),
        ]
    ]

    # Кнопка очистки только для прошедших месяцев
    now = datetime.now().astimezone()

    if (year, month) <= (now.year, now.month):
        keyboard_rows.append([
            InlineKeyboardButton(
                text=clear_text,
                callback_data=f"statistics:clear:{year}-{month:02d}"
            )
        ])

    keyboard_rows.append([
        InlineKeyboardButton(
            text=home_text,
            callback_data="menu:home"
        )
    ])

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=keyboard_rows
    )

    return "\n".join(lines), keyboard


@router.callback_query(F.data.startswith("statistics:clear:"))
async def statistics_clear_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        year_month = callback.data.split(":")[2]
        year, month = map(int, year_month.split("-"))

        if not 1 <= month <= 12:
            raise ValueError

    except (ValueError, IndexError):
        await callback.answer()
        return

    now = datetime.now().astimezone()

    if (year, month) > (now.year, now.month):
        await callback.answer(
            "Нельзя очистить текущий или будущий месяц."
            if language == "ru"
            else "Cannot clear the current or a future month.",
            show_alert=True
        )
        return

    month_names_ru = [
        "январь", "февраль", "март", "апрель",
        "май", "июнь", "июль", "август",
        "сентябрь", "октябрь", "ноябрь", "декабрь"
    ]

    month_names_en = [
        "January", "February", "March", "April",
        "May", "June", "July", "August",
        "September", "October", "November", "December"
    ]

    month_name = (
        month_names_ru[month - 1]
        if language == "ru"
        else month_names_en[month - 1]
    )

    if language == "ru":
        text = (
            "⚠️ Подтверждение очистки\n\n"
            f"Удалить все операции за {month_name} {year}?\n\n"
            "Это действие нельзя отменить."
        )
        confirm_text = "🗑 Да, удалить"
        cancel_text = "❌ Отмена"
    else:
        text = (
            "⚠️ Clear month confirmation\n\n"
            f"Delete all operations for {month_name} {year}?\n\n"
            "This action cannot be undone."
        )
        confirm_text = "🗑 Yes, delete"
        cancel_text = "❌ Cancel"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=confirm_text,
                    callback_data=f"statistics:confirm_clear:{year}-{month:02d}"
                )
            ],
            [
                InlineKeyboardButton(
                    text=cancel_text,
                    callback_data=f"statistics:month:{year}-{month:02d}"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data.startswith("statistics:confirm_clear:"))
async def statistics_confirm_clear_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        year_month = callback.data.split(":")[2]
        year, month = map(int, year_month.split("-"))

        if not 1 <= month <= 12:
            raise ValueError

    except (ValueError, IndexError):
        await callback.answer()
        return

    now = datetime.now().astimezone()

    if (year, month) > (now.year, now.month):
        await callback.answer(
            "Нельзя очистить текущий или будущий месяц."
            if language == "ru"
            else "Cannot clear the current or a future month.",
            show_alert=True
        )
        return

    deleted_count = delete_month_operations(
        telegram_id,
        year,
        month
    )

    text, keyboard = build_statistics_view(
        telegram_id,
        language,
        year,
        month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer(
        (
            f"Удалено операций: {deleted_count}"
            if language == "ru"
            else f"Deleted operations: {deleted_count}"
        ),
        show_alert=True
    )

@router.callback_query(F.data == "menu:balance")
async def menu_balance_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    text, keyboard = build_balance_view(
        telegram_id,
        language
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


# --------------------------------------------------
# Финансовый календарь
# --------------------------------------------------

def get_month_operations(operations, year, month):
    result = []

    for operation in operations:
        operation_date = datetime.fromisoformat(
            operation["created_at"]
        ).date()

        if operation_date.year == year and operation_date.month == month:
            result.append(operation)

    return result


def get_day_operations(month_operations, selected_day):
    result = []

    for operation in month_operations:
        operation_date = datetime.fromisoformat(
            operation["created_at"]
        ).date()

        if operation_date.day == selected_day:
            result.append(operation)

    result.sort(
        key=lambda operation: (
            operation["created_at"],
            operation["id"]
        )
    )

    return result


def format_operation_button(operation, language):
    operation_date = datetime.fromisoformat(
        operation["created_at"]
    )

    time = operation_date.strftime("%H:%M")
    sign = "+" if operation["type"] == "income" else "-"
    amount = format_money(operation["amount_kopecks"])

    category = category_label(
        language,
        operation["category"]
    )

    return f"{time} · {sign}{amount} · {category}"


def build_history_view(telegram_id, language, year, month):
    operations = get_operations(telegram_id=telegram_id)

    month_operations = get_month_operations(
        operations,
        year,
        month
    )

    income, expense, balance = calculate_balance(month_operations)

    month_name = MONTHS[language][month - 1]

    if language == "ru":
        income_label = "Доходы"
        expense_label = "Расходы"
        balance_label = "Баланс"
        choose_day = "Выбери дату:"
        empty_month = "В этом месяце операций пока нет."
    else:
        income_label = "Income"
        expense_label = "Expenses"
        balance_label = "Balance"
        choose_day = "Choose a date:"
        empty_month = "No transactions this month yet."

    text = (
        f"📅 {month_name} {year}\n\n"
        f"💰 {income_label}: {format_money(income)}\n"
        f"💸 {expense_label}: {format_money(expense)}\n"
        f"📊 {balance_label}: {format_money(balance)}"
    )

    days_with_operations = set()

    for operation in month_operations:
        operation_date = datetime.fromisoformat(
            operation["created_at"]
        ).date()

        days_with_operations.add(operation_date.day)

    keyboard = []

    previous_month = month - 1
    previous_year = year

    if previous_month == 0:
        previous_month = 12
        previous_year -= 1

    next_month = month + 1
    next_year = year

    if next_month == 13:
        next_month = 1
        next_year += 1

    keyboard.append([
        InlineKeyboardButton(
            text="◀️",
            callback_data=(
                f"history:month:{previous_year}-{previous_month:02d}"
            )
        ),
        InlineKeyboardButton(
            text="▶️",
            callback_data=(
                f"history:month:{next_year}-{next_month:02d}"
            )
        ),
    ])

    days_in_month = calendar.monthrange(year, month)[1]
    day_buttons = []

    for day in range(1, days_in_month + 1):
        marker = "•" if day in days_with_operations else ""

        day_buttons.append(
            InlineKeyboardButton(
                text=f"{marker}{day}",
                callback_data=(
                    f"history:day:{year}-{month:02d}-{day:02d}"
                )
            )
        )

        if len(day_buttons) == 3:
            keyboard.append(day_buttons)
            day_buttons = []

    if day_buttons:
        keyboard.append(day_buttons)

    text += (
        f"\n\n{choose_day}"
        if month_operations
        else f"\n\n{empty_month}"
    )

    keyboard.append([
        InlineKeyboardButton(
            text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
            callback_data="menu:home"
        )
    ])

    return text, InlineKeyboardMarkup(inline_keyboard=keyboard)


def build_day_view(telegram_id, language, selected_date):
    operations = get_operations(telegram_id=telegram_id)

    month_operations = get_month_operations(
        operations,
        selected_date.year,
        selected_date.month
    )

    day_operations = get_day_operations(
        month_operations,
        selected_date.day
    )

    date_text = selected_date.strftime("%d.%m.%Y")

    if language == "ru":
        title = f"📆 Операции за {date_text}"
        empty_text = "В этот день операций нет."
        back_text = "◀️ К календарю"
    else:
        title = f"📆 Transactions for {date_text}"
        empty_text = "There are no transactions on this day."
        back_text = "◀️ Calendar"

    keyboard = []

    for operation in day_operations:
        keyboard.append([
            InlineKeyboardButton(
                text=format_operation_button(operation, language),
                callback_data=(
                    f"history:operation:"
                    f"{operation['id']}:"
                    f"{selected_date.isoformat()}"
                )
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            text=back_text,
            callback_data=(
                f"history:dayback:{selected_date.isoformat()}"
            )
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
            callback_data="menu:home"
        )
    ])

    text = title

    if not day_operations:
        text += f"\n\n{empty_text}"

    return text, InlineKeyboardMarkup(inline_keyboard=keyboard)


async def refresh_history_message(
    bot,
    chat_id,
    message_id,
    telegram_id,
    language,
    year,
    month,
):
    text, keyboard = build_history_view(
        telegram_id,
        language,
        year,
        month
    )

    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        reply_markup=keyboard
    )


async def refresh_day_message(
    bot,
    chat_id,
    message_id,
    telegram_id,
    language,
    selected_date,
):
    text, keyboard = build_day_view(
        telegram_id,
        language,
        selected_date
    )

    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=text,
        reply_markup=keyboard
    )


@router.callback_query(F.data == "menu:history")
async def menu_history_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    now = datetime.now().astimezone()

    text, keyboard = build_history_view(
        telegram_id,
        language,
        now.year,
        now.month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()

@router.callback_query(F.data == "menu:statistics")
async def menu_statistics_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    now = datetime.now().astimezone()

    text, keyboard = build_statistics_view(
        telegram_id,
        language,
        now.year,
        now.month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data.startswith("history:month:"))
async def history_month_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        year_month = callback.data.split(":")[2]
        year, month = map(int, year_month.split("-"))

        if month < 1 or month > 12:
            raise ValueError

    except (ValueError, IndexError):
        await callback.answer()
        return

    text, keyboard = build_history_view(
        telegram_id,
        language,
        year,
        month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()

@router.callback_query(F.data.startswith("statistics:month:"))
async def statistics_month_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        year_month = callback.data.split(":")[2]
        year, month = map(int, year_month.split("-"))

        if month < 1 or month > 12:
            raise ValueError

    except (ValueError, IndexError):
        await callback.answer()
        return

    text, keyboard = build_statistics_view(
        telegram_id,
        language,
        year,
        month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()

@router.callback_query(F.data.startswith("history:day:"))
async def history_day_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        date_value = callback.data.split(":")[2]

        selected_date = datetime.strptime(
            date_value,
            "%Y-%m-%d"
        ).date()

    except (ValueError, IndexError):
        await callback.answer()
        return

    text, keyboard = build_day_view(
        telegram_id,
        language,
        selected_date
    )

    # Важно: редактируем текущее сообщение, а не отправляем новое.
    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data.startswith("history:dayback:"))
async def history_day_back_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    try:
        date_value = callback.data.split(":")[2]

        selected_date = datetime.strptime(
            date_value,
            "%Y-%m-%d"
        ).date()

    except (ValueError, IndexError):
        await callback.answer()
        return

    text, keyboard = build_history_view(
        telegram_id,
        language,
        selected_date.year,
        selected_date.month
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data.startswith("history:operation:"))
async def history_operation_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    parts = callback.data.split(":")

    try:
        operation_id = int(parts[2])

        selected_date = datetime.strptime(
            parts[3],
            "%Y-%m-%d"
        ).date()

    except (ValueError, IndexError):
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

    if language == "ru":
        title = f"📋 Операция #{operation_id}"
        date_label = "Дата"
        amount_label = "Сумма"
        category_text = "Категория"
        type_label = "Тип"
        income_text = "Доход"
        expense_text = "Расход"
        edit_text = "✏️ Редактировать"
        back_text = "◀️ К списку операций"
    else:
        title = f"📋 Transaction #{operation_id}"
        date_label = "Date"
        amount_label = "Amount"
        category_text = "Category"
        type_label = "Type"
        income_text = "Income"
        expense_text = "Expense"
        edit_text = "✏️ Edit"
        back_text = "◀️ Back to transactions"

    operation_date = datetime.fromisoformat(
        operation["created_at"]
    ).strftime("%d.%m.%Y %H:%M")

    operation_type = (
        income_text
        if operation["type"] == "income"
        else expense_text
    )

    text = (
        f"{title}\n\n"
        f"🕒 {date_label}: {operation_date}\n"
        f"💰 {amount_label}: {sign}{format_money(operation['amount_kopecks'])}\n"
        f"📂 {category_text}: "
        f"{category_label(language, operation['category'])}\n"
        f"🔖 {type_label}: {operation_type}"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=edit_text,
                    callback_data=(
                        f"operation_edit:open:"
                        f"{operation_id}:"
                        f"{selected_date.isoformat()}"
                    )
                )
            ],
            [
                InlineKeyboardButton(
                    text=back_text,
                    callback_data=(
                        f"history:dayback:{selected_date.isoformat()}"
                    )
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
                    callback_data="menu:home"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


# --------------------------------------------------
# Редактирование операций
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


async def restore_history_after_edit(
    bot,
    data,
    telegram_id,
    language,
):
    chat_id = data.get("history_chat_id")
    message_id = data.get("history_message_id")
    selected_date_value = data.get("history_date")

    if (
        chat_id is None
        or message_id is None
        or selected_date_value is None
    ):
        return

    selected_date = datetime.strptime(
        selected_date_value,
        "%Y-%m-%d"
    ).date()

    await refresh_day_message(
        bot,
        chat_id,
        message_id,
        telegram_id,
        language,
        selected_date
    )


@router.callback_query(F.data.startswith("operation_edit:open:"))
async def open_operation_edit(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    parts = callback.data.split(":")

    try:
        operation_id = int(parts[2])

        if len(parts) == 4:
            history_date = datetime.strptime(
                parts[3],
                "%Y-%m-%d"
            ).date()
        else:
            operation = get_operation(
                operation_id,
                telegram_id=telegram_id
            )

            if not operation:
                raise ValueError

            history_date = datetime.fromisoformat(
                operation["created_at"]
            ).date()

    except (ValueError, IndexError, TypeError):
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

    await state.clear()

    await state.update_data(
        operation_id=operation_id,
        history_chat_id=callback.message.chat.id,
        history_message_id=callback.message.message_id,
        history_date=history_date.isoformat(),
    )

    sign = "+" if operation["type"] == "income" else "-"

    text = (
        (
            f"Редактирование операции #{operation_id}\n\n"
            f"Сумма: {sign}{format_money(operation['amount_kopecks'])}\n"
            f"Категория: {category_label(language, operation['category'])}\n\n"
            "Что хочешь изменить?"
        )
        if language == "ru"
        else
        (
            f"Editing transaction #{operation_id}\n\n"
            f"Amount: {sign}{format_money(operation['amount_kopecks'])}\n"
            f"Category: {category_label(language, operation['category'])}\n\n"
            "What would you like to change?"
        )
    )

    await edit_current_screen(
        callback,
        text,
        operation_edit_keyboard(operation_id, language)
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

        text = (
            (
                f"Введи новую сумму для операции #{operation_id}.\n"
                "Например: 1500 или 250.50"
            )
            if language == "ru"
            else
            (
                f"Enter the new amount for transaction #{operation_id}.\n"
                "For example: 1500 or 250.50"
            )
        )

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="❌ Отмена" if language == "ru" else "❌ Cancel",
                        callback_data="operation_edit:cancel"
                    )
                ]
            ]
        )

        await edit_current_screen(
            callback,
            text,
            keyboard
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

        await edit_current_screen(
            callback,
            "Выбери новую категорию:"
            if language == "ru"
            else "Choose a new category:",
            InlineKeyboardMarkup(inline_keyboard=buttons)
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
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Введи корректную сумму, например 1500 или 250.50."
            if language == "ru"
            else "Enter a valid amount, for example 1500 or 250.50.",
            home_keyboard(language)
        )
        return

    if not amount.is_finite() or amount <= 0:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Сумма должна быть больше нуля."
            if language == "ru"
            else "Amount must be greater than zero.",
            home_keyboard(language)
        )
        return

    if amount > Decimal("100000000"):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Максимальная сумма одной операции — 100 000 000 руб."
            if language == "ru"
            else "The maximum transaction amount is 100,000,000 RUB.",
            home_keyboard(language)
        )
        return

    if amount != amount.quantize(Decimal("0.01")):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Можно указать не более двух знаков после запятой."
            if language == "ru"
            else "Use no more than two decimal places.",
            home_keyboard(language)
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

    await delete_user_message(message)

    if not updated:
        await state.clear()

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Не удалось изменить операцию."
            if language == "ru"
            else "Could not update the transaction.",
            home_keyboard(language)
        )
        return

    await restore_history_after_edit(
        message.bot,
        data,
        telegram_id,
        language
    )

    await state.clear()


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

    if not updated:
        await callback.answer(
            "Не удалось изменить операцию."
            if language == "ru"
            else "Could not update the transaction.",
            show_alert=True
        )
        return

    data = await state.get_data()

    await restore_history_after_edit(
        callback.bot,
        data,
        telegram_id,
        language
    )

    await state.clear()

    await callback.answer(
        "Категория обновлена."
        if language == "ru"
        else "Category updated."
    )


@router.callback_query(F.data == "operation_edit:cancel")
async def cancel_operation_edit(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)
    telegram_id = callback.from_user.id

    data = await state.get_data()

    await restore_history_after_edit(
        callback.bot,
        data,
        telegram_id,
        language
    )

    await state.clear()

    await callback.answer(
        "Редактирование отменено."
        if language == "ru"
        else "Editing cancelled."
    )


# --------------------------------------------------
# Управление категориями
# --------------------------------------------------

def categories_management_keyboard(language):
    if language == "ru":
        add_text = "➕ Добавить категорию"
        delete_text = "🗑 Удалить категорию"
    else:
        add_text = "➕ Add category"
        delete_text = "🗑 Delete category"

    return InlineKeyboardMarkup(
        inline_keyboard=[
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
            ],
            [
                InlineKeyboardButton(
                    text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
                    callback_data="menu:home"
                )
            ]
        ]
    )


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


def build_categories_view(telegram_id, language):
    income_categories = get_categories(telegram_id, "income")
    expense_categories = get_categories(telegram_id, "expense")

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

    text = (
        f"{income_title}\n{income_list}\n\n"
        f"{expense_title}\n{expense_list}"
        f"{menu_title}"
    )

    return text, categories_management_keyboard(language)


@router.callback_query(F.data == "menu:categories")
async def menu_categories_callback(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    text, keyboard = build_categories_view(
        telegram_id,
        language
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data == "categories:add")
async def start_add_category(
    callback: CallbackQuery,
    state: FSMContext
):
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

    await edit_current_screen(
        callback,
        "Для какого типа операции добавить категорию?"
        if language == "ru"
        else "For which transaction type should the category be added?",
        keyboard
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

    await edit_current_screen(
        callback,
        "Введи название новой категории (до 40 символов):"
        if language == "ru"
        else "Enter the new category name (up to 40 characters):",
        home_keyboard(language)
    )

    await callback.answer()


@router.callback_query(F.data == "categories:cancel")
async def cancel_category_management(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)

    await state.clear()

    text, keyboard = build_categories_view(
        callback.from_user.id,
        language
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.message(CategoryManagement.waiting_for_name)
async def save_new_category(
    message: Message,
    state: FSMContext
):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    category_name = message.text.strip() if message.text else ""

    if not category_name:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Название категории не может быть пустым."
            if language == "ru"
            else "Category name cannot be empty.",
            home_keyboard(language)
        )
        return

    if len(category_name) > 40:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Название категории должно быть не длиннее 40 символов."
            if language == "ru"
            else "Category name must be 40 characters or fewer.",
            home_keyboard(language)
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

        connection.execute(
            """
            UPDATE categories
            SET is_active = 1
            WHERE telegram_id = ? AND type = ? AND name = ?
            """,
            (telegram_id, operation_type, category_name)
        )

    await state.clear()
    await delete_user_message(message)

    text, keyboard = build_categories_view(
        telegram_id,
        language
    )

    await edit_screen(
        message.bot,
        telegram_id,
        message.chat.id,
        (
            f"Категория «{category_name}» добавлена.\n\n{text}"
            if language == "ru"
            else f"Category '{category_name}' has been added.\n\n{text}"
        ),
        keyboard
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
            text="◀️ Назад" if language == "ru" else "◀️ Back",
            callback_data="menu:categories"
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
            callback_data="menu:home"
        )
    ])

    text = (
        "Выбери категорию для удаления. История операций сохранится:"
        if language == "ru"
        else "Choose a category to delete. Transaction history will be preserved:"
    )

    await edit_current_screen(
        callback,
        text,
        InlineKeyboardMarkup(inline_keyboard=buttons)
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

        connection.execute(
            """
            UPDATE categories
            SET is_active = 0
            WHERE id = ? AND telegram_id = ?
            """,
            (category_id, telegram_id)
        )

    text, keyboard = build_categories_view(
        telegram_id,
        language
    )

    confirmation = (
        f"Категория «{category_label(language, category['name'])}» удалена. "
        "Старые операции сохранены.\n\n"
        if language == "ru"
        else
        f"Category '{category_label(language, category['name'])}' deleted. "
        "Previous transactions were preserved.\n\n"
    )

    await edit_current_screen(
        callback,
        confirmation + text,
        keyboard
    )

    await callback.answer()


# --------------------------------------------------
# Добавление финансовых операций
# --------------------------------------------------

@router.callback_query(F.data == "menu:add")
async def menu_add_callback(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)

    await state.clear()
    await state.set_state(AddOperation.waiting_for_type)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💰 Доход" if language == "ru" else "💰 Income",
                    callback_data="add:type:income"
                )
            ],
            [
                InlineKeyboardButton(
                    text="💸 Расход" if language == "ru" else "💸 Expense",
                    callback_data="add:type:expense"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ Отмена" if language == "ru" else "❌ Cancel",
                    callback_data="add:cancel"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        "Выбери тип операции:"
        if language == "ru"
        else "Choose transaction type:",
        keyboard
    )

    await callback.answer()


@router.callback_query(
    AddOperation.waiting_for_type,
    F.data.startswith("add:type:")
)
async def choose_operation_type(
    callback: CallbackQuery,
    state: FSMContext
):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)

    operation_type = callback.data.rsplit(":", 1)[1]

    if operation_type not in ("income", "expense"):
        await callback.answer()
        return

    await state.update_data(operation_type=operation_type)
    await state.set_state(AddOperation.waiting_for_amount)

    text = (
        "Введи сумму дохода:"
        if operation_type == "income"
        else "Введи сумму расхода:"
    ) if language == "ru" else (
        "Enter income amount:"
        if operation_type == "income"
        else "Enter expense amount:"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❌ Отмена" if language == "ru" else "❌ Cancel",
                    callback_data="add:cancel"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.message(AddOperation.waiting_for_amount)
async def enter_amount(
    message: Message,
    state: FSMContext
):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    try:
        amount = Decimal(message.text.replace(",", "."))
    except (InvalidOperation, AttributeError):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Введи корректную сумму, например 1500 или 250.50."
            if language == "ru"
            else "Enter a valid amount, for example 1500 or 250.50.",
            home_keyboard(language)
        )
        return

    if not amount.is_finite() or amount <= 0:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Сумма должна быть больше нуля."
            if language == "ru"
            else "Amount must be greater than zero.",
            home_keyboard(language)
        )
        return

    if amount > Decimal("100000000"):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Максимальная сумма одной операции — 100 000 000 руб."
            if language == "ru"
            else "The maximum transaction amount is 100,000,000 RUB.",
            home_keyboard(language)
        )
        return

    if amount != amount.quantize(Decimal("0.01")):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Можно указать не более двух знаков после запятой."
            if language == "ru"
            else "Use no more than two decimal places.",
            home_keyboard(language)
        )
        return

    await state.update_data(
        amount_kopecks=int(amount * 100)
    )

    data = await state.get_data()

    categories = get_categories(
        telegram_id,
        data["operation_type"]
    )

    await state.set_state(AddOperation.waiting_for_category)
    await delete_user_message(message)

    await edit_screen(
        message.bot,
        telegram_id,
        message.chat.id,
        "Выбери категорию:"
        if language == "ru"
        else "Choose a category:",
        category_keyboard(categories, language)
    )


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

        await show_home(
            callback.bot,
            telegram_id,
            callback.message.chat.id,
            callback.message
        )

        await callback.answer(
            "Добавление операции отменено."
            if language == "ru"
            else "Transaction cancelled."
        )
        return

    if action == "new":
        await state.set_state(AddOperation.waiting_for_custom_category)

        await edit_current_screen(
            callback,
            "Введи название новой категории:"
            if language == "ru"
            else "Enter the new category name:",
            InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="❌ Отмена" if language == "ru" else "❌ Cancel",
                            callback_data="add:cancel"
                        )
                    ]
                ]
            )
        )

        await callback.answer()
        return

    try:
        category_id = int(action)
    except ValueError:
        await callback.answer()
        return

    data = await state.get_data()
    operation_type = data.get("operation_type")

    if operation_type not in ("income", "expense"):
        await state.clear()
        await callback.answer(
            "Сессия добавления истекла. Начни заново."
            if language == "ru"
            else "Session expired. Please start again.",
            show_alert=True
        )
        return

    with get_connection() as connection:
        category = connection.execute(
            """
            SELECT name
            FROM categories
            WHERE id = ?
              AND telegram_id = ?
              AND type = ?
              AND is_active = 1
            """,
            (category_id, telegram_id, operation_type)
        ).fetchone()

    if not category:
        await callback.answer(
            "Категория не найдена."
            if language == "ru"
            else "Category not found.",
            show_alert=True
        )
        return

    operation_id = save_user_operation(
        telegram_id,
        operation_type,
        data["amount_kopecks"],
        category["name"],
    )

    await state.clear()

    await show_home(
        callback.bot,
        telegram_id,
        callback.message.chat.id,
        callback.message
    )

    await callback.answer(
        (
            f"Операция #{operation_id} добавлена."
            if language == "ru"
            else f"Transaction #{operation_id} added."
        )
    )


@router.message(AddOperation.waiting_for_custom_category)
async def enter_custom_category(
    message: Message,
    state: FSMContext
):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    category_name = message.text.strip() if message.text else ""

    if not category_name:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Название категории не может быть пустым."
            if language == "ru"
            else "Category name cannot be empty.",
            home_keyboard(language)
        )
        return

    if len(category_name) > 40:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Название категории должно быть не длиннее 40 символов."
            if language == "ru"
            else "Category name must be 40 characters or fewer.",
            home_keyboard(language)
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
    await delete_user_message(message)

    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )


@router.callback_query(F.data == "add:cancel")
async def cancel_add_callback(
    callback: CallbackQuery,
    state: FSMContext
):
    language = get_user_language(callback.from_user.id)
    telegram_id = callback.from_user.id

    await state.clear()

    await show_home(
        callback.bot,
        telegram_id,
        callback.message.chat.id,
        callback.message
    )

    await callback.answer(
        "Добавление операции отменено."
        if language == "ru"
        else "Transaction cancelled."
    )


# --------------------------------------------------
# Настройки и переключение языка
# --------------------------------------------------

@router.callback_query(F.data == "menu:settings")
async def menu_settings_callback(callback: CallbackQuery):
    language = get_user_language(callback.from_user.id)

    if language == "ru":
        text = "⚙️ Настройки\n\nВыбери язык интерфейса:"
        language_text = "🌐 Изменить язык"
        home_text = "🏠 Главное меню"
    else:
        text = "⚙️ Settings\n\nChoose interface language:"
        language_text = "🌐 Change language"
        home_text = "🏠 Main menu"

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=language_text,
                    callback_data="settings:language"
                )
            ],
            [
                InlineKeyboardButton(
                    text=home_text,
                    callback_data="menu:home"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        text,
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data == "settings:language")
async def settings_language_callback(callback: CallbackQuery):
    language = get_user_language(callback.from_user.id)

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
            ],
            [
                InlineKeyboardButton(
                    text="◀️ Назад" if language == "ru" else "◀️ Back",
                    callback_data="menu:settings"
                )
            ]
        ]
    )

    await edit_current_screen(
        callback,
        "Выбери язык интерфейса:"
        if language == "ru"
        else "Choose interface language:",
        keyboard
    )

    await callback.answer()


@router.callback_query(F.data.startswith("language:"))
async def language_callback(callback: CallbackQuery):
    language = callback.data.split(":")[1]

    if language not in ("ru", "en"):
        await callback.answer()
        return

    set_user_language(
        callback.from_user.id,
        language
    )

    await show_home(
        callback.bot,
        callback.from_user.id,
        callback.message.chat.id,
        callback.message
    )

    await callback.answer(
        "Язык изменён."
        if language == "ru"
        else "Language changed."
    )


# --------------------------------------------------

# --------------------------------------------------
# Глобальная отмена операций
# --------------------------------------------------
@router.message(Command("cancel", "отмена"))
async def global_cancel(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)
    await state.clear()
    await delete_user_message(message)
    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )
    await message.answer(
        "❌ Операция отменена." if language == "ru" else "❌ Operation cancelled."
    )


# --------------------------------------------------
# Глобальная отмена операций
# --------------------------------------------------
@router.message(Command("cancel", "отмена"))
async def global_cancel(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)
    await state.clear()
    await delete_user_message(message)
    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )
    await message.answer(
        "❌ Операция отменена." if language == "ru" else "❌ Operation cancelled."
    )

# Главное меню и совместимость с командами
# --------------------------------------------------

@router.message(Command("start", "старт"))
async def start_handler(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    chat_id = message.chat.id

    await state.clear()
    await delete_user_message(message)

    # Удаляем предыдущее главное меню
    old_message = get_menu_message(telegram_id)

    if old_message:
        old_chat_id, old_message_id = old_message

        try:
            await message.bot.delete_message(
                chat_id=old_chat_id,
                message_id=old_message_id,
            )
        except TelegramBadRequest:
            pass

    language = get_user_language(telegram_id)

    text, keyboard = build_home_view(
        telegram_id,
        language
    )

    # Отправляем новое главное меню
    new_message = await message.bot.send_message(
        chat_id=chat_id,
        text=text,
        reply_markup=keyboard,
    )

    # Сохраняем ID нового меню
    save_menu_message(
        telegram_id,
        new_message.chat.id,
        new_message.message_id
    )

    print(
        f"FinBot: новое главное меню отправлено. "
        f"chat_id={new_message.chat.id}, "
        f"message_id={new_message.message_id}"
    )

@router.callback_query(F.data == "menu:home")
async def menu_home_callback(
    callback: CallbackQuery,
    state: FSMContext
):
    await state.clear()

    await show_home(
        callback.bot,
        callback.from_user.id,
        callback.message.chat.id,
        callback.message
    )

    await callback.answer()


@router.message(Command("balance", "баланс"))
async def balance_handler(message: Message):
    telegram_id = message.from_user.id

    await delete_user_message(message)

    # Показываем главное меню с актуальным балансом
    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )

@router.message(Command("history", "история"))
async def history_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    now = datetime.now().astimezone()

    text, keyboard = build_history_view(
        telegram_id,
        language,
        now.year,
        now.month
    )

    await delete_user_message(message)

    await edit_screen(
        message.bot,
        telegram_id,
        message.chat.id,
        text,
        keyboard
    )


@router.message(Command("categories", "категории"))
async def categories_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    text, keyboard = build_categories_view(
        telegram_id,
        language
    )

    await delete_user_message(message)

    await edit_screen(
        message.bot,
        telegram_id,
        message.chat.id,
        text,
        keyboard
    )


@router.message(Command("language", "язык"))
async def language_handler(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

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
            ],
            [
                InlineKeyboardButton(
                    text="🏠 Главное меню" if language == "ru" else "🏠 Main menu",
                    callback_data="menu:home"
                )
            ]
        ]
    )

    await delete_user_message(message)

    await edit_screen(
        message.bot,
        telegram_id,
        message.chat.id,
        get_text(language, "language_prompt"),
        keyboard
    )


@router.message(Command("add", "добавить"))
async def add_handler(
    message: Message,
    state: FSMContext
):
    """
    Поддерживает старый формат:
    /add income 1500 Зарплата

    Если аргументы не переданы, открывает новый интерфейс добавления.
    """

    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    parts = message.text.split(maxsplit=3)

    if len(parts) == 1:
        await state.clear()
        await state.set_state(AddOperation.waiting_for_type)

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="💰 Доход" if language == "ru" else "💰 Income",
                        callback_data="add:type:income"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="💸 Расход" if language == "ru" else "💸 Expense",
                        callback_data="add:type:expense"
                    )
                ],
                [
                    InlineKeyboardButton(
                        text="❌ Отмена" if language == "ru" else "❌ Cancel",
                        callback_data="add:cancel"
                    )
                ]
            ]
        )

        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            "Выбери тип операции:"
            if language == "ru"
            else "Choose transaction type:",
            keyboard
        )
        return

    if len(parts) < 4:
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            get_text(language, "invalid_format"),
            home_keyboard(language)
        )
        return

    operation_type = parts[1].lower()

    if operation_type not in ("income", "expense"):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            get_text(language, "invalid_type"),
            home_keyboard(language)
        )
        return

    try:
        amount = Decimal(parts[2].replace(",", "."))

        if (
            not amount.is_finite()
            or amount <= 0
            or amount > Decimal("100000000")
            or amount != amount.quantize(Decimal("0.01"))
        ):
            raise InvalidOperation

        amount_kopecks = int(amount * 100)

        operation_id = save_user_operation(
            telegram_id,
            operation_type,
            amount_kopecks,
            parts[3].strip(),
        )

    except (InvalidOperation, ValueError):
        await delete_user_message(message)

        await edit_screen(
            message.bot,
            telegram_id,
            message.chat.id,
            get_text(language, "positive_amount"),
            home_keyboard(language)
        )
        return

    await delete_user_message(message)

    await show_home(
        message.bot,
        telegram_id,
        message.chat.id
    )