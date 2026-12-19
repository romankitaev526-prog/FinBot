
import pytest

from services.receipt_scanner import parse_receipt_text


def test_parse_receipt_with_discount():
    """Обычный чек с четырьмя товарами и скидкой."""

    text = """
    МАГАЗИН ПРОДУКТЫ
    ИНН 2540123456
    12.12.2026 14:35

    Хлеб 55.00
    Молоко 89.90
    Яблоки 149.50
    Сыр 220.00
    Скидка 20.00
    ИТОГО: 494.40
    ОПЛАТА КАРТОЙ 494.40
    """

    result = parse_receipt_text(text)

    assert result["store"] == "МАГАЗИН ПРОДУКТЫ"
    assert result["date"] == "12.12.2026 14:35"

    assert result["items"] == [
        {"name": "Хлеб", "price_kopecks": 5500},
        {"name": "Молоко", "price_kopecks": 8990},
        {"name": "Яблоки", "price_kopecks": 14950},
        {"name": "Сыр", "price_kopecks": 22000},
    ]

    assert result["discount_kopecks"] == 2000
    assert result["total_kopecks"] == 49440


def test_parse_receipt_with_decimal_comma():
    """Проверка денежных сумм с десятичной запятой."""

    text = """
    МАГАЗИН
    12.12.2026
    Хлеб 55,00
    Молоко 89,90
    ИТОГО: 144,90
    """

    result = parse_receipt_text(text)

    assert result["items"] == [
        {"name": "Хлеб", "price_kopecks": 5500},
        {"name": "Молоко", "price_kopecks": 8990},
    ]

    assert result["total_kopecks"] == 14490


def test_parse_receipt_without_discount():
    """Чек без скидки."""

    text = """
    МАГАЗИН
    12.12.2026
    Хлеб 55.00
    Молоко 89.90
    ИТОГО: 144.90
    """

    result = parse_receipt_text(text)

    assert result["discount_kopecks"] == 0
    assert result["total_kopecks"] == 14490
    assert len(result["items"]) == 2


def test_parse_receipt_without_total():
    """Чек без строки с итоговой суммой."""

    text = """
    МАГАЗИН
    12.12.2026
    Хлеб 55.00
    Молоко 89.90
    """

    result = parse_receipt_text(text)

    assert result["total_kopecks"] is None
    assert len(result["items"]) == 2


def test_parse_empty_text():
    """Пустой текст должен вызывать ValueError."""

    with pytest.raises(ValueError):
        parse_receipt_text("")
