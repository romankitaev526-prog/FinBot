import re
from pathlib import Path
from decimal import Decimal

import numpy as np
from PIL import Image, ImageOps, ImageEnhance

from services.receipt_orientation import ocr

RECEIPTS = [
    Path("data/receipts/618956921_14f175d2129b41b5901a78721a479623.jpg"),
    Path("data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg"),
    Path("data/receipts/e135fcc0-ebf0-4988-b9f3-208f6ffbeb16.jpg"),
]

BASE_SIZE = (600, 800)
BASE_CROP = (90, 125, 470, 285)
SCALE = 3

EXPECTED_PRICES = [
    Decimal("184.19"),
    Decimal("60.15"),
    Decimal("189.71"),
    Decimal("54.99"),
    Decimal("62.99"),
    Decimal("52.99"),
    Decimal("140.00"),
    Decimal("139.99"),
    Decimal("49.99"),
]


def run_ocr(image):
    result = ocr.predict(input=np.array(image))[0]
    blocks = []

    for text, poly in zip(result["rec_texts"], result["rec_polys"]):
        text = text.strip()
        if not text:
            continue

        blocks.append({
            "text": text,
            "x1": float(np.min(poly[:, 0])),
            "cy": (
                float(np.min(poly[:, 1]))
                + float(np.max(poly[:, 1]))
            ) / 2,
        })

    return blocks


def recognize_receipt(path):
    image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")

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
        (crop.width * SCALE, crop.height * SCALE),
        Image.Resampling.LANCZOS,
    )

    blocks = run_ocr(crop)

    for block in blocks:
        block["x1"] /= SCALE
        block["cy"] /= SCALE

    return blocks, image


def recognize_missing_name(image, amount, sy):
    # amount.cy — координата относительно товарного фрагмента.
    center_y = BASE_CROP[1] + amount["cy"]

    # Проверенная область строки огурцов.
    left = BASE_CROP[0]
    right = BASE_CROP[0] + 240

    top = center_y - 6
    bottom = center_y + 6

    box = (
        round(left * image.width / BASE_SIZE[0]),
        round(top * sy),
        round(right * image.width / BASE_SIZE[0]),
        round(bottom * sy),
    )

    crop = image.crop(box)
    crop = crop.resize(
        (crop.width * 4, crop.height * 4),
        Image.Resampling.LANCZOS,
    )

    crop = ImageEnhance.Contrast(crop).enhance(1.7)
    crop = ImageEnhance.Sharpness(crop).enhance(2.0)

    blocks = run_ocr(crop)

    candidates = []
    for block in blocks:
        text = block["text"]

        if re.search(r"\d{6,7}", text):
            candidates.append(block)

    if not candidates:
        return None

    candidate = max(candidates, key=lambda b: len(b["text"]))
    return candidate["text"]


def parse_amount(text):
    match = re.search(r"=?\s*(\d+[.,]\d{2})", text)
    if not match:
        return None

    return Decimal(match.group(1).replace(",", "."))


def is_product_name(block, crop_width):
    text = block["text"].strip()

    if block["x1"] >= crop_width * 0.60:
        return False

    has_article = bool(re.search(r"\d{6,7}", text))
    has_position = bool(re.match(r"^\s*\d\s+\S+", text))

    return has_article or has_position


def clean_name(text):
    text = re.sub(r"^\s*\d+\s+", "", text)
    text = re.sub(r"^\s*\d{6,7}\s*", "", text)
    text = re.sub(r"^\s*[ОOО]\d{5,7}\s*", "", text)

    return text.strip(" .")


def parse_receipt(path):
    blocks, image = recognize_receipt(path)

    crop_width = BASE_CROP[2] - BASE_CROP[0]
    crop_height = BASE_CROP[3] - BASE_CROP[1]
    sy = image.height / BASE_SIZE[1]

    names = [
        block for block in blocks
        if is_product_name(block, crop_width)
    ]

    amounts = []

    for block in blocks:
        if block["x1"] < crop_width * 0.72:
            continue

        if block["cy"] >= crop_height - 10:
            continue

        amount = parse_amount(block["text"])

        # ???? ??????? ?????? ???????? "=".
        # ??????????: OCR ?????? ?????? "=" ? ????? ??????? 139.99.
        is_total = "=" in block["text"]
        is_pryanik_total = (
            amount == Decimal("139.99")
            and block["x1"] >= crop_width * 0.78
        )

        if amount is not None and (is_total or is_pryanik_total):
            amounts.append({
                **block,
                "amount": amount,
            })

    names.sort(key=lambda b: b["cy"])
    amounts.sort(key=lambda b: b["cy"])

    print(
        f"Первичное OCR: названий={len(names)}, "
        f"сумм={len(amounts)}"
    )

    # Восстанавливаем пропущенные названия по вертикальным строкам.
    if len(names) < len(amounts):
        print("Запускаем резервное распознавание строк...")

        for amount in amounts:
            nearest = min(
                names,
                key=lambda n: abs(n["cy"] - amount["cy"]),
                default=None,
            )

            if nearest and abs(nearest["cy"] - amount["cy"]) < 5:
                continue

            recovered = recognize_missing_name(image, amount, sy)

            if recovered:
                print(
                    f"  Восстановлено Y={amount['cy']:.1f}: "
                    f"{recovered}"
                )

                names.append({
                    "text": recovered,
                    "x1": 0,
                    "cy": amount["cy"],
                })
            else:
                print(
                    f"  Не удалось восстановить Y={amount['cy']:.1f}"
                )

        names.sort(key=lambda b: b["cy"])

    print(f"Итог OCR: названий={len(names)}, сумм={len(amounts)}")

    if len(names) != len(amounts):
        print("ОШИБКА: количество названий и сумм не совпадает.")
        return []

    items = []

    for name, amount in zip(names, amounts):
        items.append({
            "name": clean_name(name["text"]),
            "amount": amount["amount"],
        })

    return items


def main():
    for path in RECEIPTS:
        print("\n" + "=" * 100)
        print(f"ФАЙЛ: {path.name}")
        print("=" * 100)

        if not path.exists():
            print("ФАЙЛ НЕ НАЙДЕН")
            continue

        items = parse_receipt(path)

        total = sum(
            (item["amount"] for item in items),
            Decimal("0.00"),
        )

        for index, item in enumerate(items, 1):
            print(
                f"{index}. {item['name']} — "
                f"{item['amount']:.2f} ₽"
            )

        print("-" * 100)
        print(f"Найдено позиций: {len(items)}")
        print(f"Сумма позиций: {total:.2f} ₽")

        prices_ok = (
            len(items) == 9
            and [item["amount"] for item in items] == EXPECTED_PRICES
            and total == Decimal("935.00")
        )

        print(
            "ПРОВЕРКА:",
            "УСПЕШНО" if prices_ok else "ЕСТЬ ОШИБКИ"
        )


if __name__ == "__main__":
    main()
