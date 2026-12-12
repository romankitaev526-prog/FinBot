from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152700.jpg")
OUTPUT_DIR = Path("test_receipts/results/overlays")

DETECTORS = [
    "PP-OCRv5_mobile_det",
    "PP-OCRv5_server_det",
]

RECOGNITION_MODEL = "eslav_PP-OCRv5_mobile_rec"


def create_overlay(image, result, output_path):
    """Рисует рамки и номера распознанных текстовых блоков."""

    visual = image.copy()
    draw = ImageDraw.Draw(visual)

    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = ImageFont.load_default()

    texts = result["rec_texts"]
    boxes = result["rec_boxes"]

    for index, (text, box) in enumerate(zip(texts, boxes)):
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

    visual.save(output_path, quality=95)


def main():
    if not IMAGE_PATH.exists():
        raise FileNotFoundError(f"Не найден файл: {IMAGE_PATH}")

    OUTPUT_DIR.mkdir(exist_ok=True)

    with Image.open(IMAGE_PATH) as source:
        image = source.convert("RGB").rotate(90, expand=True)

    image_array = np.array(image)

    print(f"Изображение: {IMAGE_PATH}")
    print(f"Размер: {image.width} x {image.height}")

    for detector_name in DETECTORS:
        print("\n" + "=" * 65)
        print(f"ДЕТЕКТОР: {detector_name}")
        print("=" * 65)

        start_time = perf_counter()

        ocr = PaddleOCR(
            text_detection_model_name=detector_name,
            text_recognition_model_name=RECOGNITION_MODEL,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            device="cpu",
        )

        init_time = perf_counter() - start_time

        recognition_start = perf_counter()
        result = ocr.predict(image_array)[0]
        recognition_time = perf_counter() - recognition_start

        texts = result["rec_texts"]
        scores = result["rec_scores"]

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
            1 for score in valid_scores if score >= 0.8
        )

        safe_name = (
            "mobile"
            if "mobile" in detector_name
            else "server"
        )

        output_path = OUTPUT_DIR / f"overlay_{safe_name}.jpg"

        create_overlay(image, result, output_path)

        print(f"Блоков распознано: {len(texts)}")
        print(f"Средняя уверенность: {average_score:.3f}")
        print(f"Блоков с уверенностью >= 0.8: {high_confidence}")
        print(f"Инициализация модели: {init_time:.2f} сек.")
        print(f"Распознавание: {recognition_time:.2f} сек.")
        print(f"Изображение: {output_path}")


if __name__ == "__main__":
    main()
