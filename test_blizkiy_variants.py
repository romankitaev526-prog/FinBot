from PIL import Image, ImageEnhance, ImageFilter
import numpy as np
from services.receipt_orientation import ocr

path = r"data\receipts\618956921_14f175d2129b41b5901a78721a479623.jpg"
image = Image.open(path).convert("RGB")
crop = image.crop((90, 125, 470, 285))

variants = {
    "contrast_1.3": ImageEnhance.Contrast(crop).enhance(1.3),
    "contrast_1.5": ImageEnhance.Contrast(crop).enhance(1.5),
    "contrast_1.7": ImageEnhance.Contrast(crop).enhance(1.7),
    "contrast_2.0": ImageEnhance.Contrast(crop).enhance(2.0),
    "contrast_1.5_sharp": ImageEnhance.Sharpness(
        ImageEnhance.Contrast(crop).enhance(1.5)
    ).enhance(2.0),
}

for name, variant in variants.items():
    variant = variant.resize(
        (variant.width * 3, variant.height * 3),
        Image.Resampling.LANCZOS
    )
    result = ocr.predict(input=np.array(variant))[0]

    print("\n" + "=" * 60)
    print(name)
    print("=" * 60)

    for text in result["rec_texts"]:
        if text.strip():
            print(text)
