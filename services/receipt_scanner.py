
import re
from decimal import Decimal
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps, ImageEnhance


# Путь к установленному Tesseract OCR.
pytesseract.pytesseract.tesseract_cmd = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe"
)


def _resize_image(image: Image.Image, max_size: int) -> Image.Image:
    """Уменьшает изображение, сохраняя пропорции."""
    image = image.copy()
    image.thumbnail(
        (max_size, max_size),
        Image.Resampling.LANCZOS
    )
    return image


def _prepare_image(image: Image.Image, max_size: int) -> Image.Image:
    """Подготавливает фотографию для OCR."""
    image = _resize_image(image, max_size)
    image = image.convert("L")
    image = ImageEnhance.Contrast(image).enhance(1.7)
    image = ImageEnhance.Sharpness(image).enhance(1.5)
    return image


def _score_text(text: str) -> int:
    """Оценивает правдоподобность распознанного текста."""
    if not text.strip():
        return 0

    score = 0

    words = re.findall(r"[А-Яа-яЁё]{3,}", text)
    score += len(words) * 3

    keywords = (
        "ИТОГО",
        "К ОПЛАТЕ",
        "КАССОВЫЙ ЧЕК",
        "ИНН",
        "СКИДКА",
        "НАЛИЧНЫМИ",
        "КАРТОЙ",
        "ПРИХОД",
    )

    upper_text = text.upper()

    for keyword in keywords:
        if keyword in upper_text:
            score += 15

    score += len(
        re.findall(r"\d{2}[./]\d{2}[./]\d{2,4}", text)
    ) * 5

    score += len(
        re.findall(r"\d+[.,]\d{2}", text)
    ) * 2

    return score


def scan_receipt(image_path: str | Path) -> str:
    """
    Распознаёт текст на фотографии.
    Сначала проверяет четыре ориентации на уменьшенной копии,
    затем выполняет полноценное распознавание выбранной ориентации.
    """
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Файл изображения не найден: {image_path}"
        )

    try:
        with Image.open(image_path) as source:
            original = ImageOps.exif_transpose(source)
            original.load()

            best_score = -1
            best_angle = 0

            # Первый этап: быстро проверяем четыре ориентации.
            for angle in (0, 90, 180, 270):
                rotated = original.rotate(
                    angle,
                    expand=True
                )

                preview = _prepare_image(rotated, 1000)

                text = pytesseract.image_to_string(
                    preview,
                    lang="rus+eng",
                    config="--psm 6"
                )

                score = _score_text(text)

                if score > best_score:
                    best_score = score
                    best_angle = angle

            # Второй этап: полноценный OCR только выбранной ориентации.
            selected = original.rotate(
                best_angle,
                expand=True
            )

            prepared = _prepare_image(selected, 2400)

            best_text = pytesseract.image_to_string(
                prepared,
                lang="rus+eng",
                config="--psm 6"
            )

            print(
                f"OCR: выбрана ориентация {best_angle}°, "
                f"оценка качества: {best_score}"
            )

    except pytesseract.TesseractNotFoundError as error:
        raise RuntimeError(
            "Tesseract OCR не найден. Проверьте путь установки."
        ) from error

    except Exception as error:
        raise RuntimeError(
            f"Ошибка обработки фотографии чека: {error}"
        ) from error

    return best_text.strip()


def _to_kopecks(value: str) -> int:
    """Преобразует денежную сумму в копейки."""
    normalized = value.replace(" ", "").replace(",", ".")
    amount = Decimal(normalized)

    return int(amount * 100)


def parse_receipt_text(text: str) -> dict:
    """Извлекает данные из распознанного текста чека."""
    if not text or not text.strip():
        raise ValueError("Текст чека пуст.")

    lines = [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]

    result = {
        "store": None,
        "date": None,
        "items": [],
        "discount_kopecks": 0,
        "total_kopecks": None,
    }

    date_pattern = re.compile(
        r"\b\d{2}\.\d{2}\.\d{4}"
        r"(?:\s+\d{2}:\d{2}(?::\d{2})?)?\b"
    )

    amount_pattern = re.compile(
        r"(?P<amount>\d[\d\s]*[.,]\d{1,2}|\d+)"
        r"\s*(?:руб\.?|р\.?)?$",
        re.IGNORECASE
    )

    for line in lines:
        upper_line = line.upper()

        # Название магазина.
        if result["store"] is None:
            if not any(
                word in upper_line
                for word in ("ИНН", "КАССОВЫЙ ЧЕК", "ЧЕК №")
            ):
                if not date_pattern.search(line):
                    result["store"] = line
                    continue

        # Дата.
        if result["date"] is None:
            date_match = date_pattern.search(line)

            if date_match:
                result["date"] = date_match.group()
                continue

        # Итоговая сумма.
        if any(
            word in upper_line
            for word in ("ИТОГО", "К ОПЛАТЕ", "ВСЕГО")
        ):
            if "ОПЛАТА" not in upper_line:
                amount_match = amount_pattern.search(line)

                if amount_match:
                    result["total_kopecks"] = _to_kopecks(
                        amount_match.group("amount")
                    )

            continue

        # Скидка.
        if "СКИДКА" in upper_line:
            amount_match = amount_pattern.search(line)

            if amount_match:
                result["discount_kopecks"] = _to_kopecks(
                    amount_match.group("amount")
                )

            continue

        # Служебные строки.
        if any(
            word in upper_line
            for word in (
                "ИНН",
                "ОПЛАТА",
                "КАРТОЙ",
                "НАЛИЧНЫМИ",
                "СДАЧА",
                "КАССА",
                "ЧЕК",
            )
        ):
            continue

        # Товары и цены.
        amount_match = amount_pattern.search(line)

        if amount_match:
            name = line[:amount_match.start()].strip()
            name = name.rstrip(" .-—")

            if name:
                result["items"].append({
                    "name": name,
                    "price_kopecks": _to_kopecks(
                        amount_match.group("amount")
                    ),
                })

    return result
