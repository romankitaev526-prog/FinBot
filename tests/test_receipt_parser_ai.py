from decimal import Decimal
from types import SimpleNamespace

from services import receipt_parser


def test_parse_receipt_ai_integration(monkeypatch, tmp_path):
    image_path = tmp_path / "receipt.jpg"
    image_path.write_bytes(b"test")

    blocks = [
        {
            "text": "КАССОВЫЙ ЧЕК",
            "x1": 10, "x2": 200,
            "y1": 10, "y2": 30,
            "cx": 105, "cy": 20,
            "confidence": 0.99,
        },
        {
            "text": "ИТОГ",
            "x1": 10, "x2": 100,
            "y1": 200, "y2": 220,
            "cx": 55, "cy": 210,
            "confidence": 0.99,
        },
        {
            "text": "=136.53",
            "x1": 700, "x2": 800,
            "y1": 200, "y2": 220,
            "cx": 750, "cy": 210,
            "confidence": 0.99,
        },
    ]

    monkeypatch.setattr(
        receipt_parser,
        "detect_receipt_orientation",
        lambda *args, **kwargs: {
            "image": SimpleNamespace(width=1000, height=1500),
            "blocks": blocks,
        },
    )

    monkeypatch.setattr(
        receipt_parser,
        "analyze_receipt_sync",
        lambda *args, **kwargs: {
            "document_type": "receipt",
            "items": [
                {"name": "Лапша", "amount": Decimal("24.09")},
                {"name": "Сдоба", "amount": Decimal("112.44")},
            ],
            "total": Decimal("136.53"),
            "warnings": [],
        },
    )

    result = receipt_parser.parse_receipt(image_path)

    assert result["success"] is True
    assert result["document_type"] == "receipt"
    assert result["parser"] == "universal_ai"
    assert result["total"] == Decimal("136.53")
    assert len(result["items"]) == 2
    assert result["items"][0]["category"] == "Продукты"
    assert result["items"][1]["category"] == "Продукты"
    assert result["errors"] == []

