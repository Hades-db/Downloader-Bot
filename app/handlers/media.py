import re
from urllib.parse import urlparse

from aiogram import Router
from aiogram.types import Message

from app import ui_text
from app.database.db_manager import save_url_formats_to_cache
from app.keyboards.inline import get_format_keyboard
from app.services.downloader import generate_url_id

router = Router()

URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_url(message: Message) -> str | None:
    """Extract the first valid HTTP(S) URL from message text, caption, or entities."""
    text = message.text or message.caption or ""
    entities = message.entities if message.text else message.caption_entities

    if entities:
        for entity in entities:
            candidate: str | None = None
            if entity.type == "text_link" and entity.url:
                candidate = entity.url
            elif entity.type == "url" and text:
                candidate = entity.extract_from(text)
            if candidate and _is_http_url(candidate):
                return candidate.strip()

    match = URL_PATTERN.search(text)
    if match:
        candidate = match.group(0).rstrip(".,);!?")
        if _is_http_url(candidate):
            return candidate
    return None


def _is_http_url(url: str) -> bool:
    parsed = urlparse(url.strip())
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


@router.message(lambda message: extract_url(message) is not None)
async def media_request(message: Message) -> None:
    """Handle incoming messages containing a URL and prompt for format selection."""
    url = extract_url(message)
    if not url:
        return

    url_id = generate_url_id(url)
    await save_url_formats_to_cache(url_id, url, ("video", "audio", "photo"))

    keyboard = await get_format_keyboard(url_id)
    await message.answer(ui_text.KB_TITLE, reply_markup=keyboard)
