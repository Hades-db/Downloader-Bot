import asyncio
import logging

from aiogram import Bot, Dispatcher

from app.config import DOWNLOADS_DIR, LOG_LEVEL, get_token
from app.database.db_manager import close_db, init_db
from app.handlers import callback, commands, media

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Initialize configuration, database, routers, and start Telegram polling."""
    token = get_token()
    bot = Bot(token=token)
    dp = Dispatcher()

    try:
        await init_db()
        DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

        dp.include_router(commands.router)
        dp.include_router(media.router)
        dp.include_router(callback.router)

        logger.info("Bot started.")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
        await close_db()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped manually.")
