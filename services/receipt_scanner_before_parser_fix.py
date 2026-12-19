import re
from datetime import datetime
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
    normalized = (
        value
        .replace(" ", "")
        .replace("\u00a0", "")
        .replace(",", ".")
    )

    amount = Decimal(normalized)

    return int(amount * 100)


def _extract_money_values(line: str) -> list:
    """Находит денежные значения с двумя знаками после разделителя."""
    pattern = re.compile(
        r"(?<!\d)"
        r"\d{1,7}[.,]\d{2}"
        r"(?!\d)"
    )

    return pattern.findall(line)


def _normalize_date(value: str):
    """Проверяет дату и возвращает её в формате YYYY-MM-DD."""
    value = value.strip().replace("/", ".").replace("-", ".")

    for date_format in ("%d.%m.%Y", "%d.%m.%y"):
        try:
            parsed = datetime.strptime(value, date_format)
            return parsed.strftime("%Y-%m-%d")
        except ValueError:
            continue

    return None


def _extract_store(lines: list):
    """Осторожно ищет название магазина в верхней части чека."""
    excluded = (
        "ПРИМОРСКИЙ КРАЙ",
        "КАССОВЫЙ ЧЕК",
        "ТРУДОВОЕ",
        "УЛ.",
        "УЛ ",
        "ИНН",
        "КУПЛЕНО",
        "ПРИХОД",
        "СМЕНА",
    )

    for line in lines[:8]:
        upper_line = line.upper()

        if any(word in upper_line for word in excluded):
            continue

        if re.search(r"\d{2}[./-]\d{2}[./-]\d{2,4}", line):
            continue

        # Название с кавычками — более надёжный кандидат.
        quoted = re.search(r'["«]([^"»]{3,40})["»]', line)

        if quoted:
            return quoted.group(1).strip()

    return None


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
        "store": _extract_store(lines),
        "date": None,
        "items": [],
        "discount_kopecks": 0,
        "total_kopecks": None,
    }

    date_pattern = re.compile(
        r"\b\d{2}[./-]\d{2}[./-]\d{2,4}\b"
    )

    # Поиск даты.
    for line in lines:
        match = date_pattern.search(line)

        if match:
            normalized_date = _normalize_date(match.group())

            if normalized_date:
                result["date"] = normalized_date
                break

    # Поиск итоговой суммы.
    total_candidates = []

    for index, line in enumerate(lines):
        upper_line = line.upper()

        if not any(
            word in upper_line
            for word in ("ИТОГО", "К ОПЛАТЕ", "ВСЕГО")
        ):
            continue

        values = _extract_money_values(line)

        if not values:
            continue

        score = 0

        if "К ОПЛАТЕ" in upper_line:
            score += 10

        if "ИТОГО" in upper_line:
            score += 5

        if "ВСЕГО" in upper_line:
            score += 3

        total_candidates.append({
            "score": score,
            "index": index,
            "amount": values[0],
        })

    if total_candidates:
        best_candidate = max(
            total_candidates,
            key=lambda item: (
                item["score"],
                -item["index"]
            )
        )

        result["total_kopecks"] = _to_kopecks(
            best_candidate["amount"]
        )

    # Поиск скидки.
    for line in lines:
        if "СКИДКА" not in line.upper():
            continue

        values = _extract_money_values(line)

        if values:
            result["discount_kopecks"] = _to_kopecks(
                values[-1]
            )
            break

    # Служебные слова и строки, которые не являются товарами.
    excluded_words = (
        "ИНН",
        "ОПЛАТА",
        "КАРТОЙ",
        "НАЛИЧНЫМИ",
        "ПОЛУЧЕНО",
        "СДАЧА",
        "КАССА",
        "КАССОВЫЙ",
        "ЧЕК",
        "ИТОГО",
        "ВСЕГО",
        "СКИДКА",
        "СУММА НДС",
        "ПРОВЕРКА ЧЕКА",
        "ВАША ЭКОНОМИЯ",
        "СМЕНА",
        "ФН ",
        "ФД ",
        "ФП ",
        "ККТ",
        "САЙТ ФНС",
        "МЕСТО РАСЧЕТОВ",
    )

    # Извлечение товарных строк.
    for line in lines:
        upper_line = line.upper()

        if any(word in upper_line for word in excluded_words):
            continue

        if date_pattern.search(line):
            continue

        values = _extract_money_values(line)

        if not values:
            continue

        # Берём последнее денежное значение в строке.
        price = values[-1]

        # Название товара находится до первой денежной суммы.
        first_price = values[0]
        price_position = line.find(first_price)

        if price_position < 0:
            continue

        name = line[:price_position].strip()
        name = name.strip(" .-—=:*")

        # Не принимаем строки без осмысленного названия.
        if len(re.findall(r"[А-Яа-яЁёA-Za-z]", name)) < 3:
            continue

        result["items"].append({
            "name": name,
            "price_kopecks": _to_kopecks(price),
        })

    return result
