from pathlib import Path

import numpy as np
from PIL import Image
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152700.jpg")

ocr = PaddleOCR(
    text_detection_model_name="PP-OCRv5_mobile_det",
    text_recognition_model_name="eslav_PP-OCRv5_mobile_rec",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=False,
    device="cpu",
)

with Image.open(IMAGE_PATH) as source:
    image = source.convert("RGB").rotate(90, expand=True)

result = ocr.predict(np.array(image))[0]

texts = result["rec_texts"]
scores = result["rec_scores"]
polys = result["rec_polys"]
boxes = result["rec_boxes"]

print(f"Размер изображения: {image.width} x {image.height}")
print(f"Распознано блоков: {len(texts)}")
print(f"rec_polys: {len(polys)}")
print(f"rec_boxes: {len(boxes)}")

print("\nПЕРВЫЕ 30 БЛОКОВ:\n")

for index, (text, score, poly, box) in enumerate(
    zip(texts, scores, polys, boxes)
):
    print(f"Блок #{index}")
    print(f"Текст: {text!r}")
    print(f"Уверенность: {float(score):.3f}")
    print(f"Полигон: {np.asarray(poly).tolist()}")
    print(f"Границы: {np.asarray(box).tolist()}")
    print("-" * 60)
