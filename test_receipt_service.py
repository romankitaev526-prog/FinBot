from pathlib import Path
from decimal import Decimal

from services.receipt_parser import parse_receipt

TESTS = [
    {
        "file": "data/receipts/IMG_20261213_150059.jpg",
        "parser": "svetofor",
        "count": 7,
        "total": Decimal("1893.38"),
    },
    {
        "file": "data/receipts/618956921_14f175d2129b41b5901a78721a479623.jpg",
        "parser": "blizkiy",
        "count": 9,
        "total": Decimal("935.00"),
    },
    {
        "file": "data/receipts/618956921_847530f7657e4d379fd3b811af659984.jpg",
        "parser": "blizkiy",
        "count": None,
        "total": None,
    },
]

passed = 0

for test in TESTS:
    filename = test["file"]

    print("\n" + "=" * 85)
    print(f"ФАЙЛ: {Path(filename).name}")
    print("=" * 85)

    result = parse_receipt(filename)

    print(f"Парсер: {result['parser']}")

    for index, item in enumerate(result["items"], 1):
        print(f"{index}. {item['name']} — {item['amount']:.2f} ₽")

    print("-" * 85)
    print(f"Позиций: {len(result['items'])}")
    print(f"Итого: {result['total']:.2f} ₽")

    for error in result["errors"]:
        print("ОШИБКА:", error)

    if test["count"] is None:
        print("ТЕСТ: ДИАГНОСТИКА — нужна сверка с оригиналом")
        continue

    success = (
        result["success"]
        and result["parser"] == test["parser"]
        and len(result["items"]) == test["count"]
        and result["total"] == test["total"]
    )

    print("ТЕСТ:", "УСПЕШНО" if success else "ОШИБКА")

    if success:
        passed += 1

print("\n" + "=" * 85)
print(f"ПОДТВЕРЖДЁННЫЕ ТЕСТЫ: {passed} из 2")
print("ТРЕТИЙ ЧЕК: диагностический, ожидает сверки")
print("=" * 85)
