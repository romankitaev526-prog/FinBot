from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152647.jpg")
OUTPUT_PATH = Path("test_receipts/results/overlays/overlay_blikiy_mobile.jpg")


def main():
    if not IMAGE_PATH.exists():
        raise FileNotFoundError(f"Не найден файл: {IMAGE_PATH}")

    with Image.open(IMAGE_PATH) as source:
        image = source.convert("RGB")

    print(f"Исходный размер: {image.width} x {image.height}")

    ocr = PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
    )

    start = perf_counter()
    result = ocr.predict(np.array(image))[0]
    elapsed = perf_counter() - start

    texts = result["rec_texts"]
    scores = result["rec_scores"]
    boxes = result["rec_boxes"]

    valid_scores = [
        float(score)
        for score in scores
        if float(score) > 0
    ]

    average_score = (
        sum(valid_scores) / len(valid_scores)
        if valid_scores
        else 0
    )

    high_confidence = sum(
        score >= 0.8 for score in valid_scores
    )

    visual = image.copy()
    draw = ImageDraw.Draw(visual)

    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = ImageFont.load_default()

    for index, box in enumerate(boxes):
        x1, y1, x2, y2 = map(int, box)

        draw.rectangle(
            (x1, y1, x2, y2),
            outline="red",
            width=3,
        )

        draw.text(
            (x1, max(0, y1 - 32)),
            str(index),
            fill="blue",
            font=font,
            stroke_width=2,
            stroke_fill="white",
        )

    visual.save(OUTPUT_PATH, quality=95)

    print(f"Распознано блоков: {len(texts)}")
    print(f"Средняя уверенность: {average_score:.3f}")
    print(f"Блоков с уверенностью >= 0.8: {high_confidence}")
    print(f"Время распознавания: {elapsed:.2f} сек.")
    print(f"Разметка сохранена: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
