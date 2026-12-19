import os
import aiohttp
import asyncio
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
BASE_URL = "https://api.groq.com/openai/v1"

async def check_groq():
    headers = {"Authorization": f"Bearer {API_KEY}"}
    
    # 1. Проверяем лимиты и баланс
    print("🔍 Проверка лимитов...")
    async with aiohttp.ClientSession() as session:
        async with session.get(f"{BASE_URL}/limits", headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                print(f"✅ Лимиты: {data}")
            else:
                text = await resp.text()
                print(f"❌ Ошибка проверки лимитов ({resp.status}): {text}")

        # 2. Список доступных моделей
        print("\n🔍 Доступные модели...")
        async with session.get(f"{BASE_URL}/models", headers=headers) as resp:
            if resp.status == 200:
                data = await resp.json()
                models = [m["id"] for m in data["data"]]
                print(f"✅ Найдено моделей: {len(models)}")
                for m in sorted(models):
                    print(f"   - {m}")
            else:
                text = await resp.text()
                print(f"❌ Ошибка получения моделей ({resp.status}): {text}")

asyncio.run(check_groq())
