from pathlib import Path
from decimal import Decimal

from services.receipt_parser import parse_receipt


RECEIPTS_DIR = Path("data/receipts")
EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def main():
    if not RECEIPTS_DIR.exists():
        print(f"ОШИБКА: папка не найдена: {RECEIPTS_DIR}")
        return

    files = sorted(
        path for path in RECEIPTS_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in EXTENSIONS
    )

    if not files:
        print("Изображения чеков не найдены.")
        return

    print(f"Найдено изображений: {len(files)}")

    for path in files:
        print("\n" + "=" * 90)
        print(f"ФАЙЛ: {path.name}")
        print("=" * 90)

        result = parse_receipt(path)

        print(f"Определённый парсер: {result['parser']}")
        print(f"Результат: {'УСПЕШНО' if result['success'] else 'ОШИБКА'}")

        for index, item in enumerate(result["items"], 1):
            print(
                f"{index}. {item['name']} — "
                f"{item['amount']:.2f} ₽"
            )

        print("-" * 90)
        print(f"Количество позиций: {len(result['items'])}")
        print(f"Сумма позиций: {result['total']:.2f} ₽")

        if result["errors"]:
            print("Ошибки:")
            for error in result["errors"]:
                print(f"  - {error}")

    print("\n" + "=" * 90)
    print("ПРОВЕРКА ВСЕХ ИЗОБРАЖЕНИЙ ЗАВЕРШЕНА")
    print("=" * 90)


if __name__ == "__main__":
    main()
