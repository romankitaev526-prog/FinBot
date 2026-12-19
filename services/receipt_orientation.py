from pathlib import Path
import re

import numpy as np
from PIL import Image, ImageOps
from paddleocr import PaddleOCR


ocr = PaddleOCR(
    text_detection_model_name="PP-OCRv5_mobile_det",
    text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    device="cpu",
)

MONEY_PATTERN = re.compile(
    r"(?<!\d)\d{1,6}[.,]\d{2}(?!\d)"
)

PRODUCT_UNITS = (
    "КГ", "ШТ", "Л", "МЛ", "ГР", "Г "
)

PRODUCT_HINTS = (
    "МОЛОКО", "ХЛЕБ", "СМЕТАНА", "СЫР",
    "МЯСО", "КУРИЦА", "СВИНИНА", "РЫБА",
    "ОВОЩ", "ФРУКТ", "БАНАН", "АПЕЛЬСИН",
    "МАНДАРИН", "ОГУРЕЦ", "ТОМАТ",
    "КАРТОФЕЛЬ", "ЛАПША", "МОРОЖЕНОЕ",
    "ПАКЕТ", "ВОДА", "СОК", "ЧАЙ",
    "КОФЕ", "САХАР", "МАСЛО", "ПРЯНИК",
)

STORE_HINTS = (
    "СВЕТОФОР",
    "ТОРГСЕРВИС",
    "БЛИЗКИЙ",
    "НЕВАДА",
    "ЭКОНОМЫЧ",
    "ПРОДСЕРВИС",
)

ORDER_HINTS = (
    "FABERLIC",
    "AVON",
    "ЗАКАЗ",
    "НОМЕР ЗАКАЗА",
)


def normalize_text(text: str) -> str:
    return re.sub(
        r"\s+",
        " ",
        text.upper(),
    ).strip()


def _extract_blocks(result) -> list[dict]:
    texts = result.get("rec_texts", [])
    polygons = result.get("rec_polys", [])
    scores = result.get("rec_scores", [])

    blocks = []

    for index, (text, polygon) in enumerate(
        zip(texts, polygons)
    ):
        if not text or not text.strip():
            continue

        polygon = np.asarray(polygon)

        if polygon.ndim != 2 or polygon.shape[1] < 2:
            continue

        x1 = float(np.min(polygon[:, 0]))
        y1 = float(np.min(polygon[:, 1]))
        x2 = float(np.max(polygon[:, 0]))
        y2 = float(np.max(polygon[:, 1]))

        confidence = (
            float(scores[index])
            if index < len(scores)
            else 0.0
        )

        blocks.append({
            "text": text.strip(),
            "x1": x1,
            "y1": y1,
            "x2": x2,
            "y2": y2,
            "cx": (x1 + x2) / 2,
            "cy": (y1 + y2) / 2,
            "confidence": confidence,
        })

    return blocks


def evaluate_text(text: str, rec_scores: list) -> dict:
    normalized = normalize_text(text)

    lines = [
        line.strip()
        for line in text.upper().splitlines()
        if line.strip()
    ]

    money_count = len(
        MONEY_PATTERN.findall(normalized)
    )

    product_count = 0

    for line in lines:
        has_hint = any(
            word in line
            for word in PRODUCT_HINTS
        )

        has_unit = any(
            unit in line
            for unit in PRODUCT_UNITS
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
        score >= 0.8
        for score in rec_scores
    )

    confidence_ratio = (
        high_confidence_count / len(rec_scores)
        if rec_scores else 0.0
    )

    content_score = (
        product_count * 10
        + money_count * 2
    )

    confidence_score = (
        average_confidence * 100
        + confidence_ratio * 50
    )

    total_score = (
        content_score + confidence_score
    )

    store_matches = [
        hint
        for hint in STORE_HINTS
        if hint in normalized
    ]

    order_matches = [
        hint
        for hint in ORDER_HINTS
        if hint in normalized
    ]

    return {
        "score": round(total_score, 2),
        "content_score": content_score,
        "confidence_score": round(
            confidence_score, 2
        ),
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
        "store_matches": store_matches,
        "order_matches": order_matches,
    }


def recognize_orientation(
    image_path: str | Path,
    angle: int,
) -> dict:
    image_path = Path(image_path)

    with Image.open(image_path) as source:
        image = ImageOps.exif_transpose(
            source
        ).convert("RGB")

    if angle:
        image = image.rotate(
            angle,
            expand=True,
        )

    result = ocr.predict(
        input=np.array(image)
    )[0]

    blocks = _extract_blocks(result)

    text = "\n".join(
        block["text"]
        for block in blocks
    )

    rec_scores = [
        block["confidence"]
        for block in blocks
    ]

    return {
        "angle": angle,
        "image": image,
        "blocks": blocks,
        "text": text,
        **evaluate_text(text, rec_scores),
    }


def detect_receipt_orientation(
    image_path: str | Path,
    verbose: bool = True,
) -> dict:
    image_path = Path(image_path)

    if not image_path.is_file():
        raise FileNotFoundError(
            f"???? ?? ??????: {image_path}"
        )

    if verbose:
        print("????????????? ??????????? ??? ?????????????? ?????????...")

    result = recognize_orientation(image_path, 0)

    result["alternatives"] = []
    result["orientation_check"] = "exif_only"

    if verbose:
        print("\\n" + "=" * 50)
        print("???? ????????: 0?")
        print(f"?????? OCR: {result['score']}")
        print(f"??????? ???????: {result['products']}")
        print(f"??????? ???????? ????????: {result['money']}")
        print("=" * 50)

    return result
