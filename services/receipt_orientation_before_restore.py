from pathlib import Path
import re

from PIL import Image
import numpy as np
from paddleocr import PaddleOCR


ocr = PaddleOCR(
    text_detection_model_name="PP-OCRv5_mobile_det",
    text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    device="cpu",
)

MONEY_PATTERN = re.compile(r"(?<!\d)\d{1,6}[.,]\d{2}(?!\d)")

PRODUCT_UNITS = ("КГ", "ШТ", "Л", "МЛ", "ГР", "Г ")

PRODUCT_HINTS = (
    "МОЛОКО", "ХЛЕБ", "СМЕТАНА", "СЫР",
    "МЯСО", "КУРИЦА", "СВИНИНА", "РЫБА",
    "ОВОЩ", "ФРУКТ", "БАНАН", "АПЕЛЬСИН",
    "МАНДАРИН", "ОГУРЕЦ", "ТОМАТ",
    "КАРТОФЕЛЬ", "ЛАПША", "МОРОЖЕНОЕ",
    "ПАКЕТ", "ВОДА", "СОК", "ЧАЙ",
    "КОФЕ", "САХАР", "МАСЛО", "ПРЯНИК",
)


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.upper()).strip()


def evaluate_text(text: str, rec_scores: list) -> dict:
    normalized = normalize_text(text)

    lines = [
        line.strip()
        for line in text.upper().splitlines()
        if line.strip()
    ]

    money_count = len(MONEY_PATTERN.findall(normalized))
    product_count = 0

    for line in lines:
        has_hint = any(
            word in line for word in PRODUCT_HINTS
        )
        has_unit = any(
            unit in line for unit in PRODUCT_UNITS
        )

        if has_hint or has_unit:
            product_count += 1

    valid_scores = [
        float(score)
        for score in rec_scores
        if score > 0
    ]

    average_confidence = (
        float(np.mean(valid_scores))
        if valid_scores else 0.0
    )

    high_confidence_count = sum(
        score >= 0.8 for score in rec_scores
    )

    confidence_ratio = (
        high_confidence_count / len(rec_scores)
        if rec_scores else 0.0
    )

    # Основные признаки: товары и денежные суммы.
    content_score = (
        product_count * 10
        + money_count * 2
    )

    # Дополнительные признаки: качество OCR.
    confidence_score = (
        average_confidence * 100
        + confidence_ratio * 50
    )

    total_score = content_score + confidence_score

    return {
        "score": round(total_score, 2),
        "content_score": content_score,
        "confidence_score": round(confidence_score, 2),
        "products": product_count,
        "money": money_count,
        "lines": len(lines),
        "average_confidence": round(
            average_confidence, 3
        ),
        "high_confidence": high_confidence_count,
        "confidence_ratio": round(
            confidence_ratio, 3
        ),
    }


def recognize_orientation(
    image_path: Path,
    angle: int,
) -> dict:
    with Image.open(image_path) as source:
        image = source.convert("RGB")

    if angle:
        image = image.rotate(angle, expand=True)

    result = ocr.predict(np.array(image))[0]

    texts = result["rec_texts"]
    rec_scores = result["rec_scores"]

    text = "\n".join(
        item for item in texts
        if item and item.strip()
    )

    return {
        "angle": angle,
        "text": text,
        **evaluate_text(text, rec_scores),
    }


def detect_receipt_orientation(
    image_path: str | Path,
) -> dict:
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Изображение не найдено: {image_path}"
        )

    results = []

    for angle in (0, 90, 180, 270):
        print(f"\nПроверяем поворот {angle}°...")

        result = recognize_orientation(
            image_path,
            angle,
        )

        results.append(result)

        print(
            f"Общая оценка: {result['score']} | "
            f"Оценка содержания: {result['content_score']} | "
            f"Оценка OCR: {result['confidence_score']}"
        )

        print(
            f"Товарных строк: {result['products']} | "
            f"Денежных сумм: {result['money']} | "
            f"Всего строк: {result['lines']}"
        )

        print(
            f"Средняя уверенность: "
            f"{result['average_confidence']} | "
            f"Блоков >= 0.8: {result['high_confidence']} | "
            f"Их доля: {result['confidence_ratio']}"
        )

    results.sort(
        key=lambda item: (
            item["score"],
            item["products"],
            item["money"],
        ),
        reverse=True,
    )

    best = results[0]

    print("\n" + "=" * 50)
    print(f"Лучшая ориентация: {best['angle']}°")
    print(f"Общая оценка: {best['score']}")
    print(f"Оценка содержания: {best['content_score']}")
    print(f"Оценка OCR: {best['confidence_score']}")
    print(f"Товарных строк: {best['products']}")
    print(f"Денежных сумм: {best['money']}")
    print(
        f"Средняя уверенность: "
        f"{best['average_confidence']}"
    )
    print("=" * 50)

    return best
