import re
from pathlib import Path
from decimal import Decimal

import numpy as np
from PIL import Image, ImageOps

from services.receipt_orientation import ocr
from services.receipt_normalizer import normalize_receipt_item


BASE_SIZE = (600, 800)
BASE_CROP = (90, 125, 470, 285)
BLIZKIY_SCALE = 3


def _run_ocr(image):
    result = ocr.predict(input=np.array(image))[0]
    blocks = []

    for text, poly in zip(result["rec_texts"], result["rec_polys"]):
        text = text.strip()

        if not text:
            continue

        x1 = float(np.min(poly[:, 0]))
        y1 = float(np.min(poly[:, 1]))
        x2 = float(np.max(poly[:, 0]))
        y2 = float(np.max(poly[:, 1]))

        blocks.append({
            "text": text,
            "x1": x1,
            "y1": y1,
            "x2": x2,
            "y2": y2,
            "cy": (y1 + y2) / 2,
        })

    return blocks


# ============================================================
# СВЕТОФОР
# ============================================================

def _parse_svetofor_amount(text):
    match = re.search(r"=\s*(\d+[.,]\d{2})", text)

    if not match:
        return None

    return Decimal(match.group(1).replace(",", "."))


def _is_svetofor_name(block):
    text = block["text"].upper().strip()

    return bool(
        re.match(r"^(КГ|ШТ)\b", text)
        or re.match(r"^(КГ|ШТ)\.", text)
    )


def _parse_svetofor(image):
    blocks = _run_ocr(image)

    amounts = []

    for block in blocks:
        if block["x1"] < 1950 or block["y1"] > 1600:
            continue

        amount = _parse_svetofor_amount(block["text"])

        if amount is not None:
            amounts.append({
                **block,
                "amount": amount,
            })

    names = [
        block for block in blocks
        if block["x1"] < 1800 and _is_svetofor_name(block)
    ]

    names.sort(key=lambda item: item["cy"])
    amounts.sort(key=lambda item: item["cy"])

    if len(names) != len(amounts):
        return [], [
            f"Количество названий ({len(names)}) "
            f"не совпадает с количеством сумм ({len(amounts)})."
        ]

    items = []

    for name, amount in zip(names, amounts):
        product_name = name["text"].strip()

        low_y = min(name["cy"], amount["cy"]) - 45
        high_y = max(name["cy"], amount["cy"]) + 45

        continuations = [
            block for block in blocks
            if 1400 <= block["x1"] < 1950
            and low_y <= block["cy"] <= high_y
            and re.search(r"[А-ЯЁ]", block["text"].upper())
            and not _is_svetofor_name(block)
            and _parse_svetofor_amount(block["text"]) is None
        ]

        for continuation in sorted(
            continuations,
            key=lambda item: item["cy"],
        ):
            extra = continuation["text"].strip()

            if extra not in product_name:
                product_name += " " + extra

        items.append({
            "name": product_name,
            "amount": amount["amount"],
        })

    return items, []


# ============================================================
# БЛИЗКИЙ
# ============================================================

def _parse_blizkiy_amount(text):
    match = re.search(r"=?\s*(\d+[.,]\d{2})", text)

    if not match:
        return None

    return Decimal(match.group(1).replace(",", "."))


def _is_blizkiy_name(block, crop_width):
    text = block["text"].strip()

    if block["x1"] >= crop_width * 0.60:
        return False

    has_article = bool(re.search(r"\d{6,7}", text))
    has_position = bool(re.match(r"^\s*\d\s+\S+", text))

    return has_article or has_position


def _clean_blizkiy_name(text):
    text = re.sub(r"^\s*\d+\s+", "", text)
    text = re.sub(r"^\s*\d{6,7}\s*", "", text)
    text = re.sub(r"^\s*[ОOО]\d{5,7}\s*", "", text)

    return text.strip(" .")


def _parse_blizkiy(image):
    sx = image.width / BASE_SIZE[0]
    sy = image.height / BASE_SIZE[1]

    crop_box = (
        round(BASE_CROP[0] * sx),
        round(BASE_CROP[1] * sy),
        round(BASE_CROP[2] * sx),
        round(BASE_CROP[3] * sy),
    )

    crop = image.crop(crop_box)

    # ?????????? ???????? ??????? ??????? ???????.
    crop_width = crop.width
    crop_height = crop.height

    crop = crop.resize(
        (
            crop.width * BLIZKIY_SCALE,
            crop.height * BLIZKIY_SCALE,
        ),
        Image.Resampling.LANCZOS,
    )

    blocks = _run_ocr(crop)

    # ???????? ?????????? OCR ? ???????? ???????? ???????.
    for block in blocks:
        block["x1"] /= BLIZKIY_SCALE
        block["cy"] /= BLIZKIY_SCALE

    names = []

    for block in blocks:
        text = block["text"].strip()

        if block["x1"] >= crop_width * 0.60:
            continue

        has_article = bool(re.search(r"\d{6,7}", text))
        has_position = bool(re.match(r"^\s*\d\s+\S+", text))

        # ????????? ?????? ?????? OCR ? ?????? ????????.
        has_ocr_article = bool(
            re.match(r"^\s*[?O?0][?3]?\d{5,7}\b", text, re.IGNORECASE)
            and re.search(r"\b(??|??|?\.)", text, re.IGNORECASE)
        )

        if has_article or has_position or has_ocr_article:
            names.append(block)

    # ???? ???????? ????? ?????? ? ?????? ???????.
    amounts = []

    for block in blocks:
        if block["x1"] < crop_width * 0.72:
            continue

        if "=" not in block["text"]:
            continue

        amount = _parse_blizkiy_amount(block["text"])

        if amount is not None:
            amounts.append({
                **block,
                "amount": amount,
            })

    names.sort(key=lambda item: item["cy"])
    amounts.sort(key=lambda item: item["cy"])

    if not names:
        return [], ["?? ??????? ?????????? ???????? ???????."]

    items = []
    used_amounts = set()

    for name in names:
        candidates = [
            (index, amount)
            for index, amount in enumerate(amounts)
            if index not in used_amounts
            and abs(amount["cy"] - name["cy"]) <= 12
        ]

        if not candidates:
            return [], [
                f"?? ??????? ????? ??? ???????: {name['text']}"
            ]

        index, amount = min(
            candidates,
            key=lambda pair: abs(pair[1]["cy"] - name["cy"]),
        )

        used_amounts.add(index)

        clean_name = _clean_blizkiy_name(name["text"])

        clean_name = re.sub(
            r"^\s*[?O?0]?[?3]?\d{5,7}\s*",
            "",
            clean_name,
            count=1,
            flags=re.IGNORECASE,
        ).strip(" .")

        items.append({
            "name": clean_name,
            "amount": amount["amount"],
        })

    return items, []


def detect_receipt_format(image):
    """
    Предварительное определение формата по ширине изображения.

    Светофор: широкие фотографии высокого разрешения.
    Близкий: фотографии около 600–960 пикселей шириной.
    """
    if image.width >= 1500:
        return "svetofor"

    return "blizkiy"


def parse_receipt(path):
    """
    Распознаёт чек и возвращает единый результат.

    Формат:
    {
        "success": bool,
        "parser": str | None,
        "items": [{"name": str, "amount": Decimal}],
        "total": Decimal,
        "errors": list[str]
    }
    """
    path = Path(path)

    if not path.exists():
        return {
            "success": False,
            "parser": None,
            "items": [],
            "total": Decimal("0.00"),
            "errors": [f"Файл не найден: {path}"],
        }

    try:
        image = ImageOps.exif_transpose(
            Image.open(path)
        ).convert("RGB")

        parser_name = detect_receipt_format(image)

        if parser_name == "svetofor":
            items, errors = _parse_svetofor(image)
        else:
            items, errors = _parse_blizkiy(image)

        # ???????????? ???????? ? ??????????? ?????????.
        items = [
            normalize_receipt_item(item)
            for item in items
        ]

        total = sum(
            (item["amount"] for item in items),
            Decimal("0.00"),
        )

        if not items and not errors:
            errors.append("Не удалось распознать товарные позиции.")

        if any(not item["name"] for item in items):
            errors.append("Обнаружена позиция без названия.")

        if any(item["amount"] <= 0 for item in items):
            errors.append("Обнаружена некорректная сумма позиции.")

        return {
            "success": bool(items) and not errors,
            "parser": parser_name,
            "items": items,
            "total": total,
            "errors": errors,
        }

    except Exception as exc:
        return {
            "success": False,
            "parser": None,
            "items": [],
            "total": Decimal("0.00"),
            "errors": [f"Ошибка обработки изображения: {exc}"],
        }
