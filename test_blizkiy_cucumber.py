from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageEnhance
from services.receipt_orientation import ocr

path = Path("data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg")

image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
crop = image.crop((0, 245, 610, 365))

crop = crop.resize((crop.width * 4, crop.height * 4))
crop = ImageEnhance.Contrast(crop).enhance(1.7)
crop = ImageEnhance.Sharpness(crop).enhance(2.0)

output = Path("data/receipts/blizkiy_cucumber_test.jpg")
crop.save(output)

print(f"Фрагмент сохранён: {output}")
print("-" * 80)

result = ocr.predict(input=np.array(crop))

for page in result:
    data = page.json
    if isinstance(data, dict):
        data = data.get("res", data)

    texts = data.get("rec_texts", [])
    scores = data.get("rec_scores", [])

    for i, text in enumerate(texts):
        score = scores[i] if i < len(scores) else 0
        print(f"{score:.3f} | {text}")
