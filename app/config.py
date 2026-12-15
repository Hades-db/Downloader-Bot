import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DOWNLOADS_DIR = Path(os.getenv("DOWNLOADS_DIR", str(BASE_DIR / "downloads")))
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///downloader.db")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
MAX_TELEGRAM_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB Telegram Bot API limit


def get_token() -> str:
    """Return the Telegram Bot API token from environment variables."""
    token = os.getenv("TOKEN", "").strip()
    if not token:
        raise ValueError("TOKEN variable is missing inside your .env file!")
    return token
