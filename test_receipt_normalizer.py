from services.receipt_normalizer import normalize_receipt_item

tests = [
    ("T.CM+)3760 CMETAHA 15", "Сметана", "Продукты"),
    ("KГ MAHДAPИН KHP DC", "Мандарины", "Продукты"),
    ("КГ ОГУРЕЦ МАЛЕНЬКИЙ КН", "Огурцы", "Продукты"),
    ("UТ.[M+17863 МОРОЖЕНОЕ", "Мороженое", "Продукты"),
    ("ИТ. КОЗИНАК ПОДСОЛНЕЧН", "Козинак", "Продукты"),
    ("ШТ. ЛАПИА КУРИЦА ДОШИР", "Лапша", "Продукты"),
    ("ШТ. ЛАПША С ГРИБАМИ JI", "Лапша", "Продукты"),
    ("ШТ. ПРЯНИК ЧЕРНОГОРСКА", "Пряник", "Продукты"),
    ("ШТ. СДОБА С МАКОМ 8ОГ", "Сдоба", "Продукты"),
    ("ШТ. ПАКЕТ МАЙКА БЕЛАЯ", "Пакет", "Другое"),
    ("КГ СВИНИНА НА КОСТИ", "Свинина", "Продукты"),
    ("ШТ. ГИРЛЯНДА УЛИЧНАЯ", "Гирлянда", "Другое"),
]

passed = 0

for raw, expected_name, expected_category in tests:
    result = normalize_receipt_item({"name": raw})

    ok = (
        result["name"] == expected_name
        and result["category"] == expected_category
    )

    print(
        f"{'OK' if ok else 'FAIL'}: {raw}\n"
        f"  Получено: {result['name']} | {result['category']}"
    )

    passed += ok

print(f"\nРЕЗУЛЬТАТ: {passed}/{len(tests)}")

assert passed == len(tests), "Есть ошибки нормализации!"
