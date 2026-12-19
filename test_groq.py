import asyncio
from services.receipt_ai import analyze_receipt

async def test():
    try:
        blocks = [
            {"text": "КАССОВЫЙ ЧЕК", "x1": 10, "y1": 10, "x2": 200, "y2": 30},
            {"text": "Молоко 50.00", "x1": 10, "y1": 50, "x2": 200, "y2": 70},
            {"text": "ИТОГ 50.00", "x1": 10, "y1": 100, "x2": 200, "y2": 120}
        ]
        result = await analyze_receipt(blocks, 1000, 1500, "receipt")
        print("✅ AI ответил успешно!")
        print(f"Тип документа: {result['document_type']}")
        print(f"Количество товаров: {len(result.get('items', []))}")
    except Exception as e:
        print(f"❌ Ошибка: {e}")

asyncio.run(test())
