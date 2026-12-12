from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import parse_qs

import cv2
import zxingcpp


IMAGES = [
    Path("test_receipts/originals/IMG_20261212_152647.jpg"),
    Path("test_receipts/originals/IMG_20261212_152700.jpg"),
]

REQUIRED_FIELDS = {"t", "s", "fn", "i", "fp", "n"}


def parse_receipt_qr(raw_text):
    params = parse_qs(raw_text, strict_parsing=True)

    missing = REQUIRED_FIELDS - params.keys()

    if missing:
        raise ValueError(f"Отсутствуют параметры: {missing}")

    values = {
        key: items[0]
        for key, items in params.items()
    }

    try:
        purchase_date = datetime.strptime(
            values["t"], "%Y%m%dT%H%M"
        )
        amount = Decimal(values["s"])
    except (ValueError, InvalidOperation) as error:
        raise ValueError(f"Ошибка формата данных: {error}")

    if amount <= 0:
        raise ValueError("Сумма должна быть больше нуля.")

    return {
        "date": purchase_date.strftime("%d.%m.%Y"),
        "time": purchase_date.strftime("%H:%M"),
        "amount": amount,
        "fn": values["fn"],
        "fd": values["i"],
        "fp": values["fp"],
        "operation_type": values["n"],
    }


def main():
    for image_path in IMAGES:
        print("\n" + "=" * 60)
        print(image_path.name)
        print("=" * 60)

        image = cv2.imread(str(image_path))

        if image is None:
            print("ОШИБКА: изображение не открыто.")
            continue

        results = zxingcpp.read_barcodes(image)

        if not results:
            print("QR не найден.")
            continue

        for result in results:
            if result.format != zxingcpp.BarcodeFormat.QRCode:
                continue

            print("Исходные данные:", result.text)

            try:
                receipt = parse_receipt_qr(result.text)
            except ValueError as error:
                print("ОШИБКА РАЗБОРА:", error)
                continue

            print("\nРаспознанные реквизиты:")
            for key, value in receipt.items():
                print(f"{key}: {value}")

            print("\nПроверка суммы:")
            print(f"{receipt['amount']:.2f} ₽")


if __name__ == "__main__":
    main()
