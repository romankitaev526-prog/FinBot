import numpy as np
from PIL import Image, ImageOps, ImageEnhance
from services.receipt_orientation import ocr

path = "data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg"

image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")

# Координаты строки огурцов в исходном изображении.
crop = image.crop((144, 274, 528, 300))
crop = crop.resize((crop.width * 4, crop.height * 4))
crop = ImageEnhance.Contrast(crop).enhance(1.7)
crop = ImageEnhance.Sharpness(crop).enhance(2.0)

result = ocr.predict(input=np.array(crop))[0]

for text, score in zip(result["rec_texts"], result["rec_scores"]):
    print(f"{score:.3f} | {text}")
