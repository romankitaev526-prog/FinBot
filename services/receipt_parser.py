import re
from pathlib import Path
from decimal import Decimal, InvalidOperation

from services.receipt_orientation import detect_receipt_orientation
from services.receipt_classifier import classify_document
from services.receipt_normalizer import normalize_receipt_item
from services.receipt_ai import analyze_receipt_sync, validate_receipt_totals


MONEY_PATTERN = re.compile(
    r"=\s*(\d{1,7}(?:[.,]\d{1,2})?)"
)

TOTAL_PATTERN = re.compile(
    r"ИТОГ(?:О)?(?:\s+К\s+ОПЛАТЕ)?|К\s+ОПЛАТЕ",
    re.IGNORECASE,
)

IGNORE_NAME_PATTERN = re.compile(
    r"ИТОГО|НАЛИЧНЫМИ|БЕЗНАЛИЧНЫМИ|"
    r"ПОЛУЧЕНО|СДАЧА|СУММА|СКИДКА|"
    r"СПАСИБО|ПОКУПКУ|МЕСТО РАСЧЕТОВ|"
    r"КАССОВЫЙ ЧЕК|ЧЕК\s+\d+|"
    r"ФН|ФД|ФП|ИНН|ККТ|САЙТ ФНС",
    re.IGNORECASE,
)


def _error_result(message, document_type="unknown"):
    return {
        "success": False,
        "document_type": document_type,
        "parser": "universal",
        "items": [],
        "total": Decimal("0.00"),
        "receipt_total": None,
        "errors": [message],
    }


def _to_decimal(value):
    try:
        return Decimal(
            str(value).replace(",", ".").strip()
        ).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return None


def _block_text(block):
    return str(block.get("text", "")).strip()


def _block_center_y(block):
    if "cy" in block:
        return float(block["cy"])

    return (
        float(block.get("y1", 0))
        + float(block.get("y2", 0))
    ) / 2


def _block_center_x(block):
    if "cx" in block:
        return float(block["cx"])

    return (
        float(block.get("x1", 0))
        + float(block.get("x2", 0))
    ) / 2


def _get_image_size(image):
    return image.width, image.height


def _find_receipt_total(blocks, image_width):
    candidates = []

    for label in blocks:
        if not TOTAL_PATTERN.search(_block_text(label)):
            continue

        label_y = _block_center_y(label)

        for block in blocks:
            text = _block_text(block)
            match = MONEY_PATTERN.search(text)

            if not match:
                continue

            x = _block_center_x(block)

            if x < image_width * 0.55:
                continue

            amount = _to_decimal(match.group(1))

            if amount is None:
                continue

            distance = abs(_block_center_y(block) - label_y)

            if distance <= 220:
                candidates.append(
                    (distance, amount)
                )

    if not candidates:
        return None, None

    candidates.sort(key=lambda item: item[0])

    distance, amount = candidates[0]

    return amount, distance


def _extract_amount_blocks(blocks, image_width, total_y):
    result = []

    for block in blocks:
        text = _block_text(block)
        match = MONEY_PATTERN.search(text)

        if not match:
            continue

        x = _block_center_x(block)
        y = _block_center_y(block)

        if x < image_width * 0.55:
            continue

        if total_y is not None and y >= total_y - 35:
            continue

        amount = _to_decimal(match.group(1))

        if amount is None or amount <= 0:
            continue

        result.append({
            "amount": amount,
            "x": x,
            "y": y,
            "block": block,
        })

    result.sort(key=lambda item: item["y"])

    return result


def _is_name_block(block, image_width):
    text = _block_text(block)

    if not text:
        return False

    x = _block_center_x(block)

    if x > image_width * 0.70:
        return False

    if not re.search(r"[А-ЯЁA-Z]", text, re.IGNORECASE):
        return False

    if IGNORE_NAME_PATTERN.search(text):
        return False

    # Не принимаем отдельные числа и знаки за названия товаров.
    if re.fullmatch(r"[\d\s.,=+\-*/%]+", text):
        return False

    return True


def _extract_name_blocks(blocks, image_width, total_y):
    result = []

    for block in blocks:
        if not _is_name_block(block, image_width):
            continue

        y = _block_center_y(block)

        if total_y is not None and y >= total_y - 35:
            continue

        result.append({
            "text": _block_text(block),
            "x": _block_center_x(block),
            "y": y,
            "block": block,
        })

    result.sort(key=lambda item: (item["y"], item["x"]))

    return result


def _build_item_name(seed, name_blocks, used_blocks):
    # Собираем фрагменты одной строки вокруг ближайшего названия.
    selected = []

    for index, block in enumerate(name_blocks):
        if index in used_blocks:
            continue

        if abs(block["y"] - seed["y"]) <= 65:
            selected.append((index, block))

    if not selected:
        return ""

    selected.sort(key=lambda item: item[1]["x"])

    name_parts = []

    for index, block in selected:
        used_blocks.add(index)

        text = block["text"].strip()

        if text and text not in name_parts:
            name_parts.append(text)

    return " ".join(name_parts).strip()


def _extract_items(blocks, image_width, total_y):
    amounts = _extract_amount_blocks(
        blocks,
        image_width,
        total_y,
    )

    names = _extract_name_blocks(
        blocks,
        image_width,
        total_y,
    )

    items = []
    errors = []
    used_names = set()

    if not amounts:
        return [], ["Не найдены суммы товарных позиций."]

    if not names:
        return [], ["Не найдены названия товаров."]

    for amount in amounts:
        candidates = [
            (index, name)
            for index, name in enumerate(names)
            if index not in used_names
            and abs(name["y"] - amount["y"]) <= 150
        ]

        if not candidates:
            errors.append(
                f"Не найдено название для суммы "
                f"{amount['amount']} ₽."
            )
            continue

        seed_index, seed = min(
            candidates,
            key=lambda pair: abs(
                pair[1]["y"] - amount["y"]
            ),
        )

        name = _build_item_name(
            seed,
            names,
            used_names,
        )

        if not name:
            errors.append(
                f"Не удалось определить название "
                f"позиции на сумму {amount['amount']} ₽."
            )
            continue

        items.append({
            "name": name,
            "amount": amount["amount"],
        })

    return items, errors


def parse_receipt(path):
    """
    Универсальный разбор кассового чека.

    OCR и классификация выполняются локально.
    Интерпретация товарных позиций выполняется через AI.
    Результат независимо проверяется Python.
    """
    path = Path(path)

    if not path.is_file():
        return _error_result(f"Файл не найден: {path}")

    try:
        orientation = detect_receipt_orientation(
            path,
            verbose=False,
        )

        image = orientation["image"]
        blocks = orientation["blocks"]

        if not blocks:
            return _error_result(
                "OCR не обнаружил текст на изображении."
            )

        classification = classify_document(blocks)
        document_type = classification["document_type"]

        if document_type == "order":
            return _error_result(
                "Документ распознан как бланк заказа. "
                "Расход не создаётся.",
                document_type="order",
            )

        if document_type != "receipt":
            return _error_result(
                "Не удалось уверенно определить тип документа.",
                document_type="unknown",
            )

        image_width, image_height = _get_image_size(image)

        # Локально ищем напечатанный итог для дополнительной сверки.
        local_total, _ = _find_receipt_total(
            blocks,
            image_width,
        )

        # AI анализирует OCR-блоки, координаты и confidence.
        ai_result = analyze_receipt_sync(
            blocks,
            image_width,
            image_height,
            document_type="receipt",
        )

        normalized_items = []
        errors = list(ai_result.get("warnings") or [])

        for position, item in enumerate(
            ai_result.get("items") or [],
            start=1,
        ):
            normalized = normalize_receipt_item(item)

            if not normalized.get("name"):
                errors.append(
                    f"AI-позиция №{position} не содержит названия."
                )
                continue

            amount = normalized.get("amount")

            if amount is None or amount <= 0:
                errors.append(
                    f"Некорректная сумма AI-позиции №{position}."
                )
                continue

            normalized_items.append(normalized)

        ai_total = ai_result.get("total")

        # Независимая проверка суммы позиций относительно итога AI.
        validation = validate_receipt_totals(
            normalized_items,
            ai_total,
        )

        if not validation["valid"]:
            errors.append(
                validation["error"]
                or "Не пройдена проверка суммы товарных позиций."
            )

        # Дополнительная сверка с итогом, найденным локальным OCR.
        if local_total is not None and ai_total is not None:
            local_difference = abs(local_total - ai_total)

            if local_difference > Decimal("0.02"):
                errors.append(
                    f"Итог AI ({ai_total} ₽) не совпадает "
                    f"с итогом локального OCR ({local_total} ₽). "
                    f"Разница: {local_difference} ₽."
                )

        if not normalized_items:
            errors.append(
                "AI не извлёк ни одной товарной позиции."
            )

        items_total = validation["items_total"]

        return {
            "success": (
                bool(normalized_items)
                and validation["valid"]
                and not errors
            ),
            "document_type": "receipt",
            "parser": "universal_ai",
            "items": normalized_items,
            "total": items_total,
            "receipt_total": ai_total,
            "errors": errors,
        }

    except Exception as exc:
        import traceback
        traceback.print_exc()

        return _error_result(
            f"Ошибка обработки чека: {exc}",
            document_type="receipt",
        )
