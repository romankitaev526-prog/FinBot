from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from services.receipt_orientation import ocr

path = Path("data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg")
image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
crop = image.crop((144, 200, 752, 456))
crop = crop.resize((crop.width * 3, crop.height * 3))

result = ocr.predict(input=np.array(crop))[0]

for text, poly in zip(result["rec_texts"], result["rec_polys"]):
    x = float(np.min(poly[:, 0])) / 3
    y = (float(np.min(poly[:, 1])) + float(np.max(poly[:, 1]))) / 6
    print(f"X={x:6.1f} Y={y:6.1f} | {text}")
