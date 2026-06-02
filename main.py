import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.storage.memory import MemoryStorage

from models import init_db
from utils.db_helpers import seed_services
from models import async_session

from handlers import common, client_vehicles, client_orders, staff

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

from dotenv import load_dotenv
load_dotenv()

async def main():
    token = os.getenv("BOT_TOKEN")
    if not token:
        raise ValueError(
            "❌ Токен не найден!\n"
            "Запустите бота так:\n"
            "  BOT_TOKEN=ваш_токен python main.py\n"
            "или создайте файл .env с содержимым:\n"
            "  BOT_TOKEN=ваш_токен"
        )

    # Try to load .env if python-dotenv available
    try:
        from dotenv import load_dotenv
        load_dotenv()
        token = os.getenv("BOT_TOKEN", token)
    except ImportError:
        pass

    # Init DB
    logger.info("Инициализация базы данных...")
    await init_db()
    async with async_session() as session:
        await seed_services(session)
    logger.info("База данных готова.")

    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Register routers
    dp.include_router(common.router)
    dp.include_router(client_vehicles.router)
    dp.include_router(client_orders.router)
    dp.include_router(staff.router)

    logger.info("Бот запущен. Нажмите Ctrl+C для остановки.")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
