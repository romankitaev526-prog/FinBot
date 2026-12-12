from pathlib import Path

import numpy as np
from PIL import Image
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152647.jpg")


def main():
    if not IMAGE_PATH.exists():
        print(f"ОШИБКА: файл не найден: {IMAGE_PATH}")
        return

    print("Загружаем Mobile OCR...")

    ocr = PaddleOCR(
        text_detection_model_name="PP-OCRv5_mobile_det",
        text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
    )

    with Image.open(IMAGE_PATH) as source:
        image = source.convert("RGB")

    print(f"Изображение: {image.width} x {image.height}")
    print("Запускаем распознавание...")

    result = ocr.predict(np.array(image))[0]

    texts = result["rec_texts"]
    scores = result["rec_scores"]
    boxes = result["rec_boxes"]

    print()
    print("=" * 90)
    print("РЕЗУЛЬТАТЫ РАСПОЗНАВАНИЯ: БЛИЗКИЙ")
    print("=" * 90)

    print(f"Всего блоков: {len(texts)}")
    print(f"Количество рамок: {len(boxes)}")
    print()

    valid_scores = [float(s) for s in scores if s > 0]

    if valid_scores:
        print(f"Средняя уверенность: {np.mean(valid_scores):.3f}")

    print()
    print("-" * 90)

    for index, (text, score, box) in enumerate(
        zip(texts, scores, boxes)
    ):
        coordinates = [int(value) for value in box]

        print(
            f"#{index:02d} | "
            f"{float(score):.3f} | "
            f"{coordinates} | "
            f"{text!r}"
        )

    print("-" * 90)
    print("Диагностика завершена.")


if __name__ == "__main__":
    main()
