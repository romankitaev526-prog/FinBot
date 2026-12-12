from pathlib import Path

import cv2


IMAGE_PATH = Path("test_receipts/originals/IMG_20261212_152647.jpg")


def try_decode(detector, image, label):
    data, points, _ = detector.detectAndDecode(image)

    print(f"\n{label}")

    if data:
        print("QR НАЙДЕН:", data)
        return True

    if points is not None:
        print("Контур QR обнаружен, но декодировать не удалось.")
    else:
        print("QR не обнаружен.")

    return False


def main():
    image = cv2.imread(str(IMAGE_PATH))

    if image is None:
        print("Не удалось открыть изображение.")
        return

    height, width = image.shape[:2]
    print(f"Изображение: {width} x {height}")

    detector = cv2.QRCodeDetector()

    # Нижняя часть чека, где расположен QR-код.
    crop = image[int(height * 0.62):int(height * 0.95), :]

    # Увеличиваем область.
    enlarged = cv2.resize(
        crop,
        None,
        fx=2,
        fy=2,
        interpolation=cv2.INTER_CUBIC,
    )

    gray = cv2.cvtColor(enlarged, cv2.COLOR_BGR2GRAY)

    variants = [
        ("Увеличенная область", enlarged),
        ("Чёрно-белое изображение", gray),
        (
            "Повышенный контраст",
            cv2.createCLAHE(
                clipLimit=2.0,
                tileGridSize=(8, 8),
            ).apply(gray),
        ),
        (
            "Адаптивная бинаризация",
            cv2.adaptiveThreshold(
                gray,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY,
                31,
                5,
            ),
        ),
    ]

    for label, variant in variants:
        try_decode(detector, variant, label)


if __name__ == "__main__":
    main()
