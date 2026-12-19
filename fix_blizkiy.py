from pathlib import Path
p = Path("test_receipt_blizkiy.py")
s = p.read_text(encoding="utf-8-sig")

s = s.replace(
    'has_article = bool(re.search(r"\\d{6,7}", text))\n    has_position = bool(re.match(r"^\\s*\\d\\s+\\S+", text))\n\n    return has_article or has_position',
    'has_article = bool(re.search(r"\\d{6,7}", text))\n    has_position = bool(re.match(r"^\\s*\\d\\s+\\S+", text))\n    has_product = any(word in text.upper() for word in (\n        "ОГУРЕЦ", "МАНДАРИН", "СМЕТАНА", "МОРОЖЕНОЕ",\n        "КОЗИНАК", "ЛАПША", "ПРЯНИК", "СДОБА"\n    ))\n\n    return has_article or has_position or has_product'
)

s = s.replace(
    '        # В правой колонке учитываем только итог после "=".\n        if "=" not in block["text"]:\n            continue\n\n',
    ''
)

p.write_text(s, encoding="utf-8")
print("Фильтры исправлены.")
