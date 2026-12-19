import asyncio
import os

from aiogram.client.session.aiohttp import AiohttpSession
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeDefault
from dotenv import load_dotenv

from bot.handlers import router
# from bot.receipt_handlers import receipt_router
from database.db import init_db


load_dotenv()


async def main():
    token = os.getenv("BOT_TOKEN")

    if not token:
        raise ValueError("Не найден BOT_TOKEN в .env")

    init_db()

    bot = Bot(
        token=token,
        session=AiohttpSession(proxy="socks5://127.0.0.1:10808")
    )
    dp = Dispatcher(storage=MemoryStorage())

    await bot.set_my_commands(
        [
            BotCommand(command="start", description="🚀 Запустить бота"),
            BotCommand(command="balance", description="💰 Показать баланс"),
            BotCommand(command="history", description="📜 История операций"),
            BotCommand(command="add", description="➕ Добавить операцию"),
            BotCommand(
                command="add_category",
                description="➕ Добавить категорию"
            ),
            BotCommand(command="language", description="🌐 Выбрать язык"),
        ],
        scope=BotCommandScopeDefault(),
        language_code="ru",
    )

    # Обработчик чеков подключаем перед основным роутером.
#     dp.include_router(receipt_router)
    dp.include_router(router)

    print("FinBot запущен!")
    print(await bot.get_me())

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
