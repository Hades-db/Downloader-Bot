from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery

from app import ui_text
from app.services.downloader import download_and_send_media

router = Router()

SUPPORTED_ACTIONS = ("video|", "audio|", "photo|")


@router.callback_query(F.data.startswith(SUPPORTED_ACTIONS))
async def format_selection(callback: CallbackQuery, bot: Bot) -> None:
    """Handle format selection callbacks and trigger media delivery."""
    if not callback.data or not callback.message:
        await callback.answer("Invalid request.", show_alert=True)
        return

    action, url_id = callback.data.split("|", 1)
    status_text = ui_text.PROCESSING_TEXT.get(action)
    if not status_text:
        await callback.answer("Unsupported format.", show_alert=True)
        return

    await callback.answer("Confirmed!")
    await callback.message.answer(status_text)
    await download_and_send_media(bot, callback.message.chat.id, url_id, media_type=action)
