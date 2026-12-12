from pathlib import Path

import numpy as np
from PIL import Image
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152647.jpg")
PRODUCT_INDICES = [7, 11, 14, 17, 21, 24, 27, 29, 33]

PAD_X = 100
PAD_Y = 35
SCALE = 2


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
    print("Первичный проход OCR...")

    result = ocr.predict(np.array(image))[0]

    texts = result["rec_texts"]
    scores = result["rec_scores"]
    boxes = result["rec_boxes"]

    print(f"Всего распознанных блоков: {len(texts)}")

    max_x = max(int(box[2]) for box in boxes)
    max_y = max(int(box[3]) for box in boxes)

    print(f"Максимальные координаты рамок: X={max_x}, Y={max_y}")

    if max_x > image.width or max_y > image.height:
        print("ОШИБКА: координаты рамок выходят за границы изображения.")
        print("Останавливаем тест.")
        return

    output_dir = Path("test_receipts/crops_blikiy")
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 90)
    print("ПОВТОРНОЕ РАСПОЗНАВАНИЕ ТОВАРНЫХ СТРОК")
    print("=" * 90)

    for index in PRODUCT_INDICES:
        if index >= len(texts):
            print(f"Пропускаем #{index}: блока нет.")
            continue

        x1, y1, x2, y2 = [
            int(value) for value in boxes[index]
        ]

        left = max(0, x1 - PAD_X)
        top = max(0, y1 - PAD_Y)
        right = min(image.width, x2 + PAD_X)
        bottom = min(image.height, y2 + PAD_Y)

        crop = image.crop((left, top, right, bottom))

        enlarged = crop.resize(
            (crop.width * SCALE, crop.height * SCALE),
            Image.Resampling.LANCZOS,
        )

        crop_path = output_dir / f"product_{index:02d}.jpg"
        enlarged.save(crop_path, quality=95)

        print("\n" + "-" * 90)
        print(f"Блок #{index}")
        print(f"Исходный текст: {texts[index]!r}")
        print(f"Исходная уверенность: {float(scores[index]):.3f}")
        print(f"Размер фрагмента: {crop.width} x {crop.height}")
        print(f"Увеличенный размер: {enlarged.width} x {enlarged.height}")

        crop_result = ocr.predict(np.array(enlarged))[0]

        crop_texts = crop_result["rec_texts"]
        crop_scores = crop_result["rec_scores"]

        if not crop_texts:
            print("Повторное распознавание: текст не найден.")
            continue

        for new_text, new_score in zip(crop_texts, crop_scores):
            print(
                f"Повторное распознавание: {new_text!r} "
                f"| уверенность: {float(new_score):.3f}"
            )

    print(f"\nФрагменты сохранены: {output_dir}")
    print("Тест завершён.")


if __name__ == "__main__":
    main()
