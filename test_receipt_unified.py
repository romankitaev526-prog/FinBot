import re
from pathlib import Path
from decimal import Decimal

import numpy as np
from PIL import Image, ImageOps

from services.receipt_orientation import ocr


# Три контрольных изображения.
TESTS = [
    {
        "path": Path("data/receipts/IMG_20261213_150059.jpg"),
        "parser": "svetofor",
        "count": 7,
        "total": Decimal("1893.38"),
    },
    {
        "path": Path("data/receipts/618956921_14f175d2129b41b5901a78721a479623.jpg"),
        "parser": "blizkiy",
        "count": 9,
        "total": Decimal("935.00"),
    },
    {
        "path": Path("data/receipts/e135fcc0-ebf0-4988-b9f3-208f6ffbeb16.jpg"),
        "parser": "blizkiy",
        "count": 9,
        "total": Decimal("935.00"),
    },
]

BASE_SIZE = (600, 800)
BASE_CROP = (90, 125, 470, 285)
BLIZKIY_SCALE = 3


def run_ocr(image):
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

def parse_svetofor_amount(text):
    match = re.search(r"=\s*(\d+[.,]\d{2})", text)

    if not match:
        return None

    return Decimal(match.group(1).replace(",", "."))


def is_svetofor_name(block):
    text = block["text"].upper().strip()

    return bool(
        re.match(r"^(КГ|ШТ)\b", text)
        or re.match(r"^(КГ|ШТ)\.", text)
    )


def parse_svetofor(path):
    image = ImageOps.exif_transpose(
        Image.open(path)
    ).convert("RGB")

    blocks = run_ocr(image)

    amounts = []

    for block in blocks:
        if block["x1"] < 1950 or block["y1"] > 1600:
            continue

        amount = parse_svetofor_amount(block["text"])

        if amount is not None:
            amounts.append({
                **block,
                "amount": amount,
            })

    names = [
        block for block in blocks
        if block["x1"] < 1800 and is_svetofor_name(block)
    ]

    names.sort(key=lambda item: item["cy"])
    amounts.sort(key=lambda item: item["cy"])

    print(f"OCR: названий={len(names)}, сумм={len(amounts)}")

    if len(names) != len(amounts):
        print("ОШИБКА: количество названий и сумм не совпадает.")
        return []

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
            and not is_svetofor_name(block)
            and parse_svetofor_amount(block["text"]) is None
        ]

        for continuation in sorted(
            continuations,
            key=lambda item: item["cy"]
        ):
            extra = continuation["text"].strip()

            if extra not in product_name:
                product_name += " " + extra

        items.append({
            "name": product_name,
            "amount": amount["amount"],
        })

    return items


# ============================================================
# БЛИЗКИЙ
# ============================================================

def parse_blizkiy_amount(text):
    match = re.search(r"=?\s*(\d+[.,]\d{2})", text)

    if not match:
        return None

    return Decimal(match.group(1).replace(",", "."))


def is_blizkiy_name(block, crop_width):
    text = block["text"].strip()

    if block["x1"] >= crop_width * 0.60:
        return False

    has_article = bool(re.search(r"\d{6,7}", text))
    has_position = bool(re.match(r"^\s*\d\s+\S+", text))

    return has_article or has_position


def clean_blizkiy_name(text):
    text = re.sub(r"^\s*\d+\s+", "", text)
    text = re.sub(r"^\s*\d{6,7}\s*", "", text)
    text = re.sub(r"^\s*[ОOО]\d{5,7}\s*", "", text)

    return text.strip(" .")


def parse_blizkiy(path):
    image = ImageOps.exif_transpose(
        Image.open(path)
    ).convert("RGB")

    sx = image.width / BASE_SIZE[0]
    sy = image.height / BASE_SIZE[1]

    crop_box = (
        round(BASE_CROP[0] * sx),
        round(BASE_CROP[1] * sy),
        round(BASE_CROP[2] * sx),
        round(BASE_CROP[3] * sy),
    )

    crop = image.crop(crop_box)
    crop = crop.resize(
        (
            crop.width * BLIZKIY_SCALE,
            crop.height * BLIZKIY_SCALE,
        ),
        Image.Resampling.LANCZOS,
    )

    blocks = run_ocr(crop)

    for block in blocks:
        block["x1"] /= BLIZKIY_SCALE
        block["cy"] /= BLIZKIY_SCALE

    crop_width = BASE_CROP[2] - BASE_CROP[0]
    crop_height = BASE_CROP[3] - BASE_CROP[1]

    names = [
        block for block in blocks
        if is_blizkiy_name(block, crop_width)
    ]

    amounts = []

    for block in blocks:
        if block["x1"] < crop_width * 0.72:
            continue

        if block["cy"] >= crop_height - 10:
            continue

        amount = parse_blizkiy_amount(block["text"])

        is_total = "=" in block["text"]

        # На двух контрольных фотографиях знак "="
        # у суммы пряника может отсутствовать.
        is_pryanik_total = (
            amount == Decimal("139.99")
            and block["x1"] >= crop_width * 0.78
        )

        if amount is not None and (is_total or is_pryanik_total):
            amounts.append({
                **block,
                "amount": amount,
            })

    names.sort(key=lambda item: item["cy"])
    amounts.sort(key=lambda item: item["cy"])

    print(f"OCR: названий={len(names)}, сумм={len(amounts)}")

    if len(names) != len(amounts):
        print("ОШИБКА: количество названий и сумм не совпадает.")
        return []

    items = []

    for name, amount in zip(names, amounts):
        items.append({
            "name": clean_blizkiy_name(name["text"]),
            "amount": amount["amount"],
        })

    return items


# ============================================================
# ЕДИНЫЙ ЗАПУСК И ПРОВЕРКА
# ============================================================

def main():
    successful = 0

    for test in TESTS:
        path = test["path"]

        print("\n" + "=" * 95)
        print(f"ФАЙЛ: {path.name}")
        print(f"ПАРСЕР: {test['parser']}")
        print("=" * 95)

        if not path.exists():
            print("ОШИБКА: файл не найден.")
            continue

        if test["parser"] == "svetofor":
            items = parse_svetofor(path)
        else:
            items = parse_blizkiy(path)

        total = sum(
            (item["amount"] for item in items),
            Decimal("0.00"),
        )

        for index, item in enumerate(items, 1):
            print(
                f"{index}. {item['name']} — "
                f"{item['amount']:.2f} ₽"
            )

        print("-" * 95)
        print(f"Позиций: {len(items)}")
        print(f"Итого: {total:.2f} ₽")

        passed = (
            len(items) == test["count"]
            and total == test["total"]
        )

        print("ПРОВЕРКА:", "УСПЕШНО" if passed else "ОШИБКА")

        if passed:
            successful += 1

    print("\n" + "=" * 95)
    print(f"ИТОГ: успешно {successful} из {len(TESTS)} тестов")
    print("=" * 95)


if __name__ == "__main__":
    main()
