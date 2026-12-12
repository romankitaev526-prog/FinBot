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

image_path = "test_receipts/originals/IMG_20261212_152700.jpg"

with Image.open(image_path) as source:
    original = source.convert("RGB")

for angle in (0, 90, 180, 270):
    print(f"\n{'=' * 45}")
    print(f"ПОВОРОТ {angle}°")
    print("=" * 45)

    image = original.rotate(angle, expand=True)
    result = ocr.predict(np.array(image))[0]

    texts = result["rec_texts"]
    scores = result["rec_scores"]

    valid_scores = [
        score for score in scores
        if score > 0
    ]

    average = (
        float(np.mean(valid_scores))
        if valid_scores else 0
    )

    high_count = sum(
        score >= 0.8 for score in scores
    )

    low_count = sum(
        0 < score < 0.5 for score in scores
    )

    print(f"Всего блоков: {len(texts)}")
    print(f"Средняя уверенность: {average:.3f}")
    print(f"Уверенность >= 0.8: {high_count}")
    print(f"Уверенность < 0.5: {low_count}")
    print(
        "Непустых текстовых блоков:",
        sum(bool(text.strip()) for text in texts)
    )
