from pathlib import Path

import cv2
import zxingcpp


IMAGES = [
    Path("test_receipts/originals/IMG_20261212_152647.jpg"),
    Path("test_receipts/originals/IMG_20261212_152700.jpg"),
]


def main():
    for image_path in IMAGES:
        print("\n" + "=" * 70)
        print(f"ФАЙЛ: {image_path.name}")
        print("=" * 70)

        image = cv2.imread(str(image_path))

        if image is None:
            print("ОШИБКА: не удалось открыть изображение.")
            continue

        print(f"Размер: {image.shape[1]} x {image.shape[0]}")

        results = zxingcpp.read_barcodes(image)

        if not results:
            print("QR-коды не найдены.")
            continue

        for index, result in enumerate(results, 1):
            print(f"\nQR #{index}")
            print(f"Тип: {result.format}")
            print(f"Содержимое: {result.text}")


if __name__ == "__main__":
    main()
