import os
import json
from dotenv import load_dotenv

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = "gemini-2.0-flash"

# Безопасная проверка доступности Gemini
HAS_GEMINI = bool(GEMINI_API_KEY)
genai = None

if HAS_GEMINI:
    try:
        import google.generativeai as genai_module
        genai = genai_module
    except ImportError:
        HAS_GEMINI = False
        print("⚠️ Библиотека google-generativeai не установлена. OCR через AI недоступен.")

SYSTEM_PROMPT = """
Ты анализируешь OCR-блоки кассовых чеков для FinBot.
Координаты начинаются в левом верхнем углу изображения.
Группируй блоки в строки товаров по их координатам.
Для каждой товарной позиции верни:
- name: название товара;
- amount: итоговая стоимость всей позиции (не цена за единицу!);
- quantity: количество или вес, если распознаны;
- unit: единица измерения;
- category: предполагаемая категория.
ВАЖНО:
1. amount - стоимость всей строки. Например: 70.00 x 2 = 140.00.
2. Не включай НДС, промежуточные итоги, оплату, сдачу, скидки в список товаров.
3. total - только напечатанный итог к оплате. Не вычисляй его сам.
4. Если сумму товара нельзя определить, amount должен быть null.
5. Не придумывай названия и суммы.
6. Верни ТОЛЬКО JSON без пояснений.
Структура ответа:
{
  "document_type": "receipt",
  "store": null,
  "date": null,
  "time": null,
  "total": null,
  "payment_method": null,
  "discount": null,
  "items": [
    {
      "name": "Название товара",
      "amount": 140.00,
      "quantity": 2,
      "unit": "шт",
      "category": "Продукты"
    }
  ],
  "confidence": 0.9,
  "warnings": []
}
"""

def analyze_receipt_sync(blocks, image_width, image_height, document_type="receipt"):
    if not HAS_GEMINI or genai is None:
        raise RuntimeError(
            "Gemini API недоступен. Проверьте наличие GEMINI_API_KEY в .env "
            "и установку библиотеки google-generativeai."
        )
    
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(GEMINI_MODEL)
    payload = {
        "document_type_hint": document_type,
        "image_width": image_width,
        "image_height": image_height,
        "blocks": blocks,
    }
    response = model.generate_content(
        [SYSTEM_PROMPT, json.dumps(payload, ensure_ascii=False)],
        generation_config={"response_mime_type": "application/json"}
    )
    try:
        result = json.loads(response.text)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"Gemini вернул некорректный JSON: {e}")
    if "items" not in result:
        result["items"] = []
    if "document_type" not in result:
        result["document_type"] = document_type
    return result
