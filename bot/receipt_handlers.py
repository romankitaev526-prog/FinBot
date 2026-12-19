import asyncio
import threading

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

from database.db import get_connection, get_user_language
from services.receipt_parser import parse_receipt
from services.receipt_normalizer import (
    normalize_product_name,
    detect_product_category,
)


receipt_router = Router()

RECEIPTS_DIR = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "receipts"
)

OCR_LOCK = threading.Lock()


class ReceiptEdit(StatesGroup):
    waiting_for_name = State()


def parse_receipt_safely(image_path):
    with OCR_LOCK:
        return parse_receipt(image_path)


def amount_to_kopecks(amount: Decimal) -> int:
    return int((amount * 100).quantize(Decimal("1")))


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def product_key(name):
    return normalize_product_name(name).casefold().strip()


def get_receipt(receipt_id, telegram_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT *
            FROM receipts
            WHERE id = ? AND telegram_id = ?
            """,
            (receipt_id, telegram_id),
        ).fetchone()


def get_receipt_items(receipt_id):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT id, position, name, total_price_kopecks,
                   category, suggested_category
            FROM receipt_items
            WHERE receipt_id = ?
            ORDER BY position
            """,
            (receipt_id,),
        ).fetchall()


def get_preferred_category(telegram_id, name):
    key = product_key(name)

    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT p.category
            FROM product_category_preferences AS p
            JOIN categories AS c
              ON c.telegram_id = p.telegram_id
             AND c.name = p.category
             AND c.type = 'expense'
             AND c.is_active = 1
            WHERE p.telegram_id = ?
              AND p.product_key = ?
            ORDER BY p.selection_count DESC,
                     p.updated_at DESC
            LIMIT 1
            """,
            (telegram_id, key),
        ).fetchone()

    if row:
        return row["category"]

    return detect_product_category(name)


def receipt_keyboard(receipt_id, items, language):
    buttons = []

    for item in items:
        name = item["name"]
        price = item["total_price_kopecks"] / 100
        category = item["category"]

        buttons.append([
            InlineKeyboardButton(
                text=(
                    f"{item['position']}. {name[:24]} — "
                    f"{price:.2f} ₽ · {category[:18]}"
                    if language == "ru"
                    else
                    f"{item['position']}. {name[:24]} — "
                    f"{price:.2f} RUB · {category[:18]}"
                ),
                callback_data=f"receipt:item:{receipt_id}:{item['id']}",
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text=(
                "✅ Подтвердить чек"
                if language == "ru"
                else "✅ Confirm receipt"
            ),
            callback_data=f"receipt:confirm:{receipt_id}",
        )
    ])

    buttons.append([
        InlineKeyboardButton(
            text=(
                "❌ Отменить чек"
                if language == "ru"
                else "❌ Cancel receipt"
            ),
            callback_data=f"receipt:cancel:{receipt_id}",
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def receipt_text(receipt_id, items, total_kopecks, language):
    if language == "ru":
        lines = [
            f"Чек #{receipt_id}",
            "",
            "Проверьте распознанные товары:",
            "",
        ]
    else:
        lines = [
            f"Receipt #{receipt_id}",
            "",
            "Review recognized items:",
            "",
        ]

    for item in items:
        price = item["total_price_kopecks"] / 100
        lines.append(
            f"• {item['name']} — {price:.2f} ₽ "
            f"({item['category']})"
        )

    total = total_kopecks / 100

    lines.extend([
        "",
        f"{'Итого' if language == 'ru' else 'Total'}: "
        f"{total:.2f} {'₽' if language == 'ru' else 'RUB'}",
        "",
        (
            "Нажмите на товар, чтобы изменить название или категорию. "
            "Расходы появятся только после подтверждения."
            if language == "ru"
            else
            "Tap an item to edit its name or category. "
            "Expenses will be created only after confirmation."
        ),
    ])

    return "\n".join(lines)


async def show_receipt(message, receipt_id, telegram_id, language):
    receipt = get_receipt(receipt_id, telegram_id)

    if not receipt or receipt["status"] != "pending":
        return

    items = get_receipt_items(receipt_id)

    if language == "ru":
        total = receipt["total_kopecks"] or 0
    else:
        total = receipt["total_kopecks"] or 0

    await message.edit_text(
        receipt_text(receipt_id, items, total, language),
        reply_markup=receipt_keyboard(receipt_id, items, language),
    )


async def show_item_details(callback, receipt_id, item_id, language):
    telegram_id = callback.from_user.id
    receipt = get_receipt(receipt_id, telegram_id)

    if not receipt or receipt["status"] != "pending":
        await callback.answer("Чек уже недоступен", show_alert=True)
        return

    with get_connection() as connection:
        item = connection.execute(
            """
            SELECT *
            FROM receipt_items
            WHERE id = ? AND receipt_id = ?
            """,
            (item_id, receipt_id),
        ).fetchone()

    if not item:
        await callback.answer("Товар не найден", show_alert=True)
        return

    price = item["total_price_kopecks"] / 100

    if language == "ru":
        text = (
            f"Товар: {item['name']}\n"
            f"Стоимость: {price:.2f} ₽\n"
            f"Категория: {item['category']}\n\n"
            "Выберите, что хотите изменить:"
        )
        name_button = "✏️ Изменить название"
        category_button = "📂 Изменить категорию"
        back_button = "⬅️ К списку товаров"
    else:
        text = (
            f"Product: {item['name']}\n"
            f"Price: {price:.2f} RUB\n"
            f"Category: {item['category']}\n\n"
            "Choose what to edit:"
        )
        name_button = "✏️ Edit name"
        category_button = "📂 Change category"
        back_button = "⬅️ Back to items"

    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text=name_button,
                callback_data=f"receipt:name:{receipt_id}:{item_id}",
            )
        ],
        [
            InlineKeyboardButton(
                text=category_button,
                callback_data=f"receipt:categories:{receipt_id}:{item_id}",
            )
        ],
        [
            InlineKeyboardButton(
                text=back_button,
                callback_data=f"receipt:back:{receipt_id}",
            )
        ],
    ])

    await callback.message.edit_text(text, reply_markup=keyboard)


async def show_item_categories(
    callback,
    receipt_id,
    item_id,
    language,
):
    from bot.handlers import get_categories, category_label

    telegram_id = callback.from_user.id
    receipt = get_receipt(receipt_id, telegram_id)

    if not receipt or receipt["status"] != "pending":
        await callback.answer("Чек уже недоступен", show_alert=True)
        return

    categories = get_categories(telegram_id, "expense")
    buttons = []

    for category in categories:
        buttons.append([
            InlineKeyboardButton(
                text=category_label(language, category["name"]),
                callback_data=(
                    f"receipt:setcategory:{receipt_id}:"
                    f"{item_id}:{category['id']}"
                ),
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            text="⬅️ Назад" if language == "ru" else "⬅️ Back",
            callback_data=f"receipt:item:{receipt_id}:{item_id}",
        )
    ])

    text = (
        "Выберите категорию товара:"
        if language == "ru"
        else "Choose the product category:"
    )

    await callback.message.edit_text(
        text,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
    )


@receipt_router.message(ReceiptEdit.waiting_for_name, F.text)
async def save_edited_product_name(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)
    data = await state.get_data()

    receipt_id = data["receipt_id"]
    item_id = data["item_id"]
    chat_id = data["chat_id"]
    message_id = data["message_id"]

    new_name = message.text.strip()

    if not new_name or len(new_name) > 120:
        await message.answer(
            "Название должно содержать от 1 до 120 символов."
            if language == "ru"
            else "Name must contain 1 to 120 characters."
        )
        return

    receipt = get_receipt(receipt_id, telegram_id)

    if not receipt or receipt["status"] != "pending":
        await state.clear()
        await message.answer(
            "Этот чек уже недоступен."
            if language == "ru"
            else "This receipt is no longer available."
        )
        return

    with get_connection() as connection:
        item = connection.execute(
            """
            SELECT category, suggested_category
            FROM receipt_items
            WHERE id = ? AND receipt_id = ?
            """,
            (item_id, receipt_id),
        ).fetchone()

        if not item:
            await state.clear()
            return

        new_suggestion = get_preferred_category(
            telegram_id,
            new_name,
        )

        old_suggestion = item["suggested_category"]

        # Если категория не менялась вручную, обновляем её
        # вместе с автоматической рекомендацией.
        new_category = (
            new_suggestion
            if item["category"] == old_suggestion
            else item["category"]
        )

        connection.execute(
            """
            UPDATE receipt_items
            SET name = ?,
                category = ?,
                suggested_category = ?
            WHERE id = ? AND receipt_id = ?
            """,
            (
                normalize_product_name(new_name),
                new_category,
                new_suggestion,
                item_id,
                receipt_id,
            ),
        )

    await state.clear()
    await message.delete()

    items = get_receipt_items(receipt_id)

    await message.bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text=receipt_text(
            receipt_id,
            items,
            receipt["total_kopecks"] or 0,
            language,
        ),
        reply_markup=receipt_keyboard(receipt_id, items, language),
    )


@receipt_router.message(F.photo)
async def receive_receipt_photo(message: Message):
    telegram_id = message.from_user.id
    language = get_user_language(telegram_id)

    RECEIPTS_DIR.mkdir(parents=True, exist_ok=True)

    photo = message.photo[-1]
    file_info = await message.bot.get_file(photo.file_id)

    filename = f"{telegram_id}_{uuid4().hex}.jpg"
    image_path = RECEIPTS_DIR / filename

    await message.bot.download(
        file_info,
        destination=image_path,
    )

    now = now_iso()

    try:
        with get_connection() as connection:
            cursor = connection.execute(
                """
                INSERT INTO receipts (
                    telegram_id,
                    image_path,
                    file_id,
                    status,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, ?, 'pending', ?, ?)
                """,
                (
                    telegram_id,
                    str(image_path),
                    photo.file_id,
                    now,
                    now,
                ),
            )

            receipt_id = cursor.lastrowid

    except Exception:
        if image_path.exists():
            image_path.unlink()
        raise

    status_message = await message.answer(
        (
            f"Чек #{receipt_id} сохранён.\nРаспознаю товары и суммы..."
            if language == "ru"
            else
            f"Receipt #{receipt_id} saved.\nRecognizing products and amounts..."
        )
    )

    result = await asyncio.to_thread(
        parse_receipt_safely,
        image_path,
    )

    if not result["success"]:
        errors = "\n".join(
            f"• {error}" for error in result["errors"]
        )

        await status_message.edit_text(
            (
                f"Не удалось распознать чек #{receipt_id}.\n\n"
                f"{errors}\n\nФотография сохранена. Расход не добавлен."
                if language == "ru"
                else
                f"Could not recognize receipt #{receipt_id}.\n\n"
                f"{errors}\n\nPhoto saved. No expense was added."
            )
        )
        return

    with get_connection() as connection:
        for position, item in enumerate(result["items"], start=1):
            suggested = get_preferred_category(
                telegram_id,
                item["name"],
            )

            connection.execute(
                """
                INSERT INTO receipt_items (
                    receipt_id,
                    position,
                    name,
                    total_price_kopecks,
                    category,
                    suggested_category
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt_id,
                    position,
                    item["name"],
                    amount_to_kopecks(item["amount"]),
                    suggested,
                    suggested,
                ),
            )

        connection.execute(
            """
            UPDATE receipts
            SET total_kopecks = ?,
                updated_at = ?
            WHERE id = ? AND telegram_id = ?
            """,
            (
                amount_to_kopecks(result["total"]),
                now_iso(),
                receipt_id,
                telegram_id,
            ),
        )

    items = get_receipt_items(receipt_id)

    await status_message.edit_text(
        receipt_text(
            receipt_id,
            items,
            amount_to_kopecks(result["total"]),
            language,
        ),
        reply_markup=receipt_keyboard(receipt_id, items, language),
    )


@receipt_router.callback_query(F.data.startswith("receipt:"))
async def receipt_callback(callback: CallbackQuery, state: FSMContext):
    telegram_id = callback.from_user.id
    language = get_user_language(telegram_id)
    parts = callback.data.split(":")

    action = parts[1]

    if action == "item":
        await state.clear()
        await callback.answer()
        await show_item_details(
            callback,
            int(parts[2]),
            int(parts[3]),
            language,
        )
        return

    if action == "back":
        receipt_id = int(parts[2])
        receipt = get_receipt(receipt_id, telegram_id)

        await callback.answer()

        if receipt and receipt["status"] == "pending":
            items = get_receipt_items(receipt_id)
            await callback.message.edit_text(
                receipt_text(
                    receipt_id,
                    items,
                    receipt["total_kopecks"] or 0,
                    language,
                ),
                reply_markup=receipt_keyboard(
                    receipt_id,
                    items,
                    language,
                ),
            )
        return

    if action == "name":
        receipt_id = int(parts[2])
        item_id = int(parts[3])
        receipt = get_receipt(receipt_id, telegram_id)

        if not receipt or receipt["status"] != "pending":
            await callback.answer("Чек уже недоступен", show_alert=True)
            return

        await state.update_data(
            receipt_id=receipt_id,
            item_id=item_id,
            chat_id=callback.message.chat.id,
            message_id=callback.message.message_id,
        )
        await state.set_state(ReceiptEdit.waiting_for_name)

        await callback.message.edit_text(
            (
                "Введите новое название товара:"
                if language == "ru"
                else "Enter the new product name:"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="❌ Отмена" if language == "ru" else "❌ Cancel",
                        callback_data=f"receipt:item:{receipt_id}:{item_id}",
                    )
                ]
            ]),
        )

        await callback.answer()
        return

    if action == "categories":
        await callback.answer()
        await show_item_categories(
            callback,
            int(parts[2]),
            int(parts[3]),
            language,
        )
        return

    if action == "setcategory":
        receipt_id = int(parts[2])
        item_id = int(parts[3])
        category_id = int(parts[4])

        receipt = get_receipt(receipt_id, telegram_id)

        if not receipt or receipt["status"] != "pending":
            await callback.answer("Чек уже недоступен", show_alert=True)
            return

        with get_connection() as connection:
            category = connection.execute(
                """
                SELECT name
                FROM categories
                WHERE id = ?
                  AND telegram_id = ?
                  AND type = 'expense'
                  AND is_active = 1
                """,
                (category_id, telegram_id),
            ).fetchone()

            if not category:
                await callback.answer(
                    "Категория недоступна",
                    show_alert=True,
                )
                return

            connection.execute(
                """
                UPDATE receipt_items
                SET category = ?
                WHERE id = ? AND receipt_id = ?
                """,
                (category["name"], item_id, receipt_id),
            )

        await callback.answer("Категория изменена")
        await show_item_details(
            callback,
            receipt_id,
            item_id,
            language,
        )
        return

    if action == "cancel":
        receipt_id = int(parts[2])

        with get_connection() as connection:
            connection.execute(
                """
                UPDATE receipts
                SET status = 'cancelled',
                    updated_at = ?
                WHERE id = ?
                  AND telegram_id = ?
                  AND status = 'pending'
                """,
                (now_iso(), receipt_id, telegram_id),
            )

        await state.clear()
        await callback.message.edit_text(
            (
                f"Чек #{receipt_id} отменён. Расходы не добавлены."
                if language == "ru"
                else
                f"Receipt #{receipt_id} cancelled. No expenses added."
            )
        )
        await callback.answer()
        return

    if action == "confirm":
        receipt_id = int(parts[2])
        receipt = get_receipt(receipt_id, telegram_id)

        if not receipt or receipt["status"] != "pending":
            await callback.answer(
                "Чек уже обработан или недоступен.",
                show_alert=True,
            )
            return

        items = get_receipt_items(receipt_id)

        if not items:
            await callback.answer(
                "В чеке нет товаров.",
                show_alert=True,
            )
            return

        totals_by_category = {}

        for item in items:
            category = item["category"]
            totals_by_category[category] = (
                totals_by_category.get(category, 0)
                + item["total_price_kopecks"]
            )

        receipt_total = sum(
            item["total_price_kopecks"] for item in items
        )

        if receipt["total_kopecks"] != receipt_total:
            await callback.answer(
                "Сумма товаров не совпадает с итогом чека.",
                show_alert=True,
            )
            return

        now = now_iso()

        try:
            with get_connection() as connection:
                current_receipt = connection.execute(
                    """
                    SELECT status
                    FROM receipts
                    WHERE id = ? AND telegram_id = ?
                    """,
                    (receipt_id, telegram_id),
                ).fetchone()

                if not current_receipt or current_receipt["status"] != "pending":
                    await callback.answer(
                        "Чек уже обработан.",
                        show_alert=True,
                    )
                    return

                operation_ids = []

                for category, amount in totals_by_category.items():
                    cursor = connection.execute(
                        """
                        INSERT INTO operations (
                            type,
                            amount_kopecks,
                            category,
                            created_at,
                            telegram_id
                        )
                        VALUES ('expense', ?, ?, ?, ?)
                        """,
                        (
                            amount,
                            category,
                            now,
                            telegram_id,
                        ),
                    )

                    operation_id = cursor.lastrowid
                    operation_ids.append(operation_id)

                    connection.execute(
                        """
                        INSERT INTO receipt_operations (
                            receipt_id,
                            operation_id
                        )
                        VALUES (?, ?)
                        """,
                        (receipt_id, operation_id),
                    )

                legacy_operation_id = (
                    operation_ids[0]
                    if len(operation_ids) == 1
                    else None
                )

                connection.execute(
                    """
                    UPDATE receipts
                    SET status = 'confirmed',
                        operation_id = ?,
                        updated_at = ?
                    WHERE id = ?
                      AND telegram_id = ?
                      AND status = 'pending'
                    """,
                    (
                        legacy_operation_id,
                        now,
                        receipt_id,
                        telegram_id,
                    ),
                )

                # Учимся только на категориях, которые пользователь
                # изменил вручную относительно автоматической подсказки.
                for item in items:
                    if item["category"] == item["suggested_category"]:
                        continue

                    connection.execute(
                        """
                        INSERT INTO product_category_preferences (
                            telegram_id,
                            product_key,
                            category,
                            selection_count,
                            updated_at
                        )
                        VALUES (?, ?, ?, 1, ?)
                        ON CONFLICT (
                            telegram_id,
                            product_key,
                            category
                        )
                        DO UPDATE SET
                            selection_count =
                                selection_count + 1,
                            updated_at = excluded.updated_at
                        """,
                        (
                            telegram_id,
                            product_key(item["name"]),
                            item["category"],
                            now,
                        ),
                    )

        except Exception:
            await callback.answer(
                "Не удалось сохранить расходы. Попробуйте ещё раз.",
                show_alert=True,
            )
            raise

        await state.clear()

        total = receipt_total / 100

        await callback.message.edit_text(
            (
                f"✅ Чек #{receipt_id} подтверждён.\n\n"
                f"Создано операций: {len(operation_ids)}\n"
                f"Общая сумма расходов: {total:.2f} ₽"
                if language == "ru"
                else
                f"✅ Receipt #{receipt_id} confirmed.\n\n"
                f"Operations created: {len(operation_ids)}\n"
                f"Total expenses: {total:.2f} RUB"
            )
        )
        await callback.answer()
        return
