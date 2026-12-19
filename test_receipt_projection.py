from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from services.receipt_orientation import ocr

RECEIPTS = [
    Path("data/receipts/618956921_14f175d2129b41b5901a78721a479623.jpg"),
    Path("data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg"),
    Path("data/receipts/e135fcc0-ebf0-4988-b9f3-208f6ffbeb16.jpg"),
]

BASE_SIZE = (600, 800)
BASE_CROP = (90, 125, 470, 285)
SCALE = 3


def main():
    for path in RECEIPTS:
        print("\n" + "=" * 100)
        print(f"ФАЙЛ: {path.name}")
        print("=" * 100)

        if not path.exists():
            print("ФАЙЛ НЕ НАЙДЕН")
            continue

        image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        width, height = image.size

        sx = width / BASE_SIZE[0]
        sy = height / BASE_SIZE[1]

        crop_box = (
            round(BASE_CROP[0] * sx),
            round(BASE_CROP[1] * sy),
            round(BASE_CROP[2] * sx),
            round(BASE_CROP[3] * sy),
        )

        print(f"Размер фото: {width}x{height}")
        print(f"Область OCR: {crop_box}")

        crop = image.crop(crop_box)
        crop = crop.resize(
            (crop.width * SCALE, crop.height * SCALE),
            Image.Resampling.LANCZOS,
        )

        result = ocr.predict(np.array(crop))[0]

        blocks = []
        for text, poly in zip(result["rec_texts"], result["rec_polys"]):
            text = text.strip()
            if not text:
                continue

            x1 = float(np.min(poly[:, 0])) / SCALE
            y1 = float(np.min(poly[:, 1])) / SCALE

            blocks.append({
                "text": text,
                "x1": x1,
                "cy": (
                    float(np.min(poly[:, 1])) +
                    float(np.max(poly[:, 1]))
                ) / (2 * SCALE),
            })

        for block in sorted(blocks, key=lambda b: b["cy"]):
            print(
                f"Y={block['cy']:6.1f} "
                f"X={block['x1']:6.1f} | {block['text']}"
            )

        print(f"Всего блоков: {len(blocks)}")


if __name__ == "__main__":
    main()
