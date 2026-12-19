import re

_TRANSLATION = str.maketrans({
    "A": "А",
    "B": "В",
    "C": "С",
    "E": "Е",
    "H": "Н",
    "K": "К",
    "M": "М",
    "O": "О",
    "P": "Р",
    "T": "Т",
    "X": "Х",
})

PRODUCT_RULES = [
    (("СМЕТАНА",), "Сметана"),
    (("МАНДАРИН",), "Мандарины"),
    (("ОГУРЕЦ", "ОГУРЦЫ"), "Огурцы"),
    (("МОРОЖЕНОЕ",), "Мороженое"),
    (("КОЗИНАК",), "Козинак"),
    (("ЛАПША", "ЛАПИА"), "Лапша"),
    (("ПРЯНИК",), "Пряник"),
    (("СДОБА",), "Сдоба"),

    (("АПЕЛЬСИН",), "Апельсины"),
    (("ГОРОШЕК",), "Горошек зелёный"),
    (("БАНАН",), "Бананы"),
    (("СВИНИНА",), "Свинина"),
    (("ТУШКА ЦБ", "ЦБ"), "Курица"),
]

def _prepare_text(text: str) -> str:
    text = text.upper().translate(_TRANSLATION)
    text = re.sub(r"[^А-ЯЁ0-9 ]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_product_name(raw_name: str) -> str:
    prepared = _prepare_text(raw_name)

    for keywords, normalized_name in PRODUCT_RULES:
        if any(any(word == keyword if len(keyword) <= 2 else word.startswith(keyword) for word in prepared.split()) for keyword in keywords):
            return normalized_name

    if "ГИРЛЯНДА" in prepared:
        return "Гирлянда"

    if "ПАКЕТ" in prepared:
        return "Пакет"

    return raw_name.strip()


def detect_product_category(raw_name: str) -> str:
    normalized = normalize_product_name(raw_name)

    known_products = {
        "Сметана",
        "Мандарины",
        "Огурцы",
        "Мороженое",
        "Козинак",
        "Лапша",
        "Пряник",
        "Сдоба",
        "Апельсины",
        "Горошек зелёный",
        "Бананы",
        "Свинина",
        "Курица",
    }

    if normalized in known_products:
        return "Продукты"

    return "Другое"


def normalize_receipt_item(item: dict) -> dict:
    raw_name = item.get("name", "")

    return {
        **item,
        "name": normalize_product_name(raw_name),
        "category": detect_product_category(raw_name),
    }



