import aiohttp
import asyncio

async def check_ip():
    async with aiohttp.ClientSession() as session:
        async with session.get("https://api.ipify.org?format=json") as resp:
            data = await resp.json()
            print(f"Твой текущий IP: {data['ip']}")
            
            # Попробуем запрос к Groq БЕЗ заголовков авторизации
            async with session.get("https://api.groq.com/openai/v1/models") as resp2:
                print(f"Запрос к Groq без ключа: {resp2.status}")
                if resp2.status == 401:
                    print("✅ Groq доступен! Проблема именно в ключе/авторизации.")
                elif resp2.status == 403:
                    print("❌ Groq блокирует твой IP полностью.")

asyncio.run(check_ip())
