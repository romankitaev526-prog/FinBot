from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from paddleocr import PaddleOCR


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152700.jpg")
OUTPUT_PATH = Path("test_receipts/results/overlays/coordinates_overlay.jpg")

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

draw = ImageDraw.Draw(image)

try:
    font = ImageFont.truetype("arial.ttf", 28)
except OSError:
    font = ImageFont.load_default()

for index, (text, box) in enumerate(
    zip(result["rec_texts"], result["rec_boxes"])
):
    x1, y1, x2, y2 = map(int, box)

    draw.rectangle(
        (x1, y1, x2, y2),
        outline="red",
        width=3,
    )

    label = str(index)

    draw.text(
        (x1, max(0, y1 - 32)),
        label,
        fill="blue",
        font=font,
        stroke_width=2,
        stroke_fill="white",
    )

image.save(OUTPUT_PATH, quality=95)

print(f"Изображение сохранено: {OUTPUT_PATH}")
print(f"Размер: {image.width} x {image.height}")
print(f"Размечено блоков: {len(result['rec_texts'])}")
