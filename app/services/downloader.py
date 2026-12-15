import asyncio
import hashlib
import logging
import os
import re
import time
import uuid
from typing import Any
from urllib.parse import urljoin, urlparse

import aiohttp
import yt_dlp
from aiogram import Bot
from aiogram.exceptions import TelegramEntityTooLarge
from aiogram.types import BufferedInputFile, FSInputFile

from app.config import DOWNLOADS_DIR, MAX_TELEGRAM_FILE_SIZE_BYTES
from app.database.db_manager import get_cached_media, update_file_id_in_cache

logger = logging.getLogger(__name__)

OG_IMAGE_PATTERNS = (
    re.compile(
        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
        re.IGNORECASE,
    ),
)

MAX_PHOTO_FETCH_BYTES = 20 * 1024 * 1024
MAX_HTML_SNIFF_BYTES = 512 * 1024


class FileTooLargeError(Exception):
    """Raised when a downloaded file exceeds Telegram Bot API upload limits."""


def generate_url_id(url: str) -> str:
    """Generate a deterministic 32-character identifier for a URL."""
    return hashlib.md5(url.encode("utf-8")).hexdigest()


def _build_ydl_opts(media_type: str, unique_prefix: str) -> dict[str, Any]:
    if media_type == "photo":
        return {
            "skip_download": True,
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }

    fmt = (
        "best[ext=mp4][filesize<50M]/bestvideo[ext=mp4][filesize<45M]+bestaudio[ext=m4a]/"
        "best[filesize<50M]/best[ext=mp4]/best"
        if media_type == "video"
        else "bestaudio[ext=m4a][filesize<50M]/bestaudio[filesize<50M]/bestaudio/best"
    )
    return {
        "format": fmt,
        "outtmpl": str(DOWNLOADS_DIR / f"{unique_prefix}.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }


def _extract_media_sync(url: str, media_type: str, unique_prefix: str) -> dict[str, str]:
    DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
    ydl_opts = _build_ydl_opts(media_type, unique_prefix)

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=(media_type != "photo"))
        if not info:
            raise ValueError("No media information returned by extractor.")

        if "entries" in info and info["entries"]:
            info = next((entry for entry in info["entries"] if entry), info)

        if media_type == "photo":
            photo_url = info.get("thumbnail")
            if not photo_url and info.get("thumbnails"):
                photo_url = info["thumbnails"][-1].get("url")
            if not photo_url:
                raise ValueError("Could not extract image from this link.")
            return {"kind": "photo_url", "photo_url": photo_url}

        requested = info.get("requested_downloads") or []
        filepath = requested[0].get("filepath") if requested else None
        if not filepath:
            filepath = ydl.prepare_filename(info)

        if not os.path.exists(filepath):
            matches = list(DOWNLOADS_DIR.glob(f"{unique_prefix}.*"))
            if matches:
                filepath = str(matches[0])

        return {"kind": "file", "filepath": filepath}


async def _fetch_photo_fallback(url: str) -> tuple[str | None, bytes | None, str]:
    """Fallback image extractor for direct image URLs and OpenGraph HTML pages."""
    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None, None, "image.jpg"

    timeout = aiohttp.ClientTimeout(total=15)
    headers = {"User-Agent": "Mozilla/5.0"}

    async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
        async with session.get(url, allow_redirects=True) as response:
            if response.status >= 400:
                return None, None, "image.jpg"

            content_type = response.headers.get("Content-Type", "").lower()
            if content_type.startswith("image/"):
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_PHOTO_FETCH_BYTES:
                    raise FileTooLargeError("Image exceeds maximum allowed size.")
                data = await response.content.read(MAX_PHOTO_FETCH_BYTES + 1)
                if len(data) > MAX_PHOTO_FETCH_BYTES:
                    raise FileTooLargeError("Image exceeds maximum allowed size.")
                ext = content_type.split("/", 1)[1].split(";", 1)[0].strip() or "jpg"
                return None, data, f"image.{ext}"

            if "text/html" in content_type:
                raw_html = await response.content.read(MAX_HTML_SNIFF_BYTES)
                html = raw_html.decode("utf-8", errors="ignore")
                for pattern in OG_IMAGE_PATTERNS:
                    match = pattern.search(html)
                    if match:
                        return urljoin(str(response.url), match.group(1)), None, "image.jpg"

    return None, None, "image.jpg"


async def _send_cached_media(
    bot: Bot,
    chat_id: int,
    file_id: str,
    media_type: str,
    send_as_document: bool,
) -> bool:
    """Attempt to deliver media using a cached Telegram file_id."""
    try:
        if media_type == "video":
            if send_as_document:
                await bot.send_document(chat_id, file_id)
            else:
                await bot.send_video(chat_id, file_id)
        elif media_type == "audio":
            await bot.send_audio(chat_id, file_id)
        elif media_type == "photo":
            await bot.send_photo(chat_id, file_id)
        else:
            return False
        return True
    except Exception:
        logger.warning("Failed to send cached file_id for %s; re-downloading.", media_type)
        return False


def _cleanup_temp_files(unique_prefix: str, filepath: str | None = None) -> None:
    """Remove temporary downloaded files for a single job."""
    if filepath and os.path.exists(filepath):
        try:
            os.remove(filepath)
        except OSError:
            logger.warning("Failed to remove temporary file: %s", filepath)

    if DOWNLOADS_DIR.exists():
        for leftover in DOWNLOADS_DIR.glob(f"{unique_prefix}.*"):
            try:
                leftover.unlink(missing_ok=True)
            except OSError:
                logger.warning("Failed to remove leftover file: %s", leftover)


async def download_and_send_media(
    bot: Bot,
    chat_id: int,
    url_id: str,
    media_type: str,
) -> None:
    """Download or retrieve cached media and send it to the target Telegram chat."""
    cached = await get_cached_media(url_id, media_type)
    if not cached:
        await bot.send_message(chat_id, "❌ Error: Session expired. Please send the link again.")
        return

    if cached.tg_file_id:
        delivered = await _send_cached_media(
            bot,
            chat_id,
            cached.tg_file_id,
            media_type,
            getattr(cached, "send_as_document", False),
        )
        if delivered:
            return

    unique_prefix = f"{url_id}_{uuid.uuid4().hex[:8]}"
    filepath: str | None = None
    start_time = time.monotonic()

    try:
        if media_type == "photo":
            try:
                result = await asyncio.to_thread(
                    _extract_media_sync, cached.raw_url, "photo", unique_prefix
                )
                elapsed = time.monotonic() - start_time
                msg = await bot.send_photo(
                    chat_id,
                    result["photo_url"],
                    caption=f"Done! Extraction time: {elapsed:.2f} seconds.",
                )
            except Exception:
                photo_url, image_bytes, filename = await _fetch_photo_fallback(cached.raw_url)
                elapsed = time.monotonic() - start_time
                if image_bytes:
                    photo_input = BufferedInputFile(image_bytes, filename=filename)
                    msg = await bot.send_photo(
                        chat_id,
                        photo_input,
                        caption=f"Done! Extraction time: {elapsed:.2f} seconds.",
                    )
                elif photo_url:
                    msg = await bot.send_photo(
                        chat_id,
                        photo_url,
                        caption=f"Done! Extraction time: {elapsed:.2f} seconds.",
                    )
                else:
                    raise ValueError("Could not extract an image from this link.")

            if msg.photo:
                await update_file_id_in_cache(url_id, media_type, msg.photo[-1].file_id)
            return

        result = await asyncio.to_thread(
            _extract_media_sync, cached.raw_url, media_type, unique_prefix
        )
        filepath = result["filepath"]

        if not os.path.exists(filepath):
            raise FileNotFoundError("Downloaded file was not found on disk.")

        file_size = os.path.getsize(filepath)
        if file_size > MAX_TELEGRAM_FILE_SIZE_BYTES:
            raise FileTooLargeError(
                f"Downloaded file is {file_size / (1024 * 1024):.1f} MB, exceeding the 50 MB limit."
            )

        elapsed = time.monotonic() - start_time
        media_file = FSInputFile(filepath)

        if media_type == "video":
            try:
                msg = await bot.send_video(
                    chat_id,
                    media_file,
                    caption=f"Done! Loading time: {elapsed:.2f} seconds.",
                )
                if msg.video:
                    await update_file_id_in_cache(
                        url_id, media_type, msg.video.file_id, send_as_document=False
                    )
            except TelegramEntityTooLarge:
                raise
            except Exception:
                logger.warning("send_video failed, falling back to send_document.", exc_info=True)
                msg = await bot.send_document(
                    chat_id,
                    media_file,
                    caption=f"Done (Sent as document due to player codecs)! Time: {elapsed:.2f}s.",
                )
                if msg.document:
                    await update_file_id_in_cache(
                        url_id, media_type, msg.document.file_id, send_as_document=True
                    )
        elif media_type == "audio":
            msg = await bot.send_audio(
                chat_id,
                media_file,
                caption=f"Done! Loading time: {elapsed:.2f} seconds.",
            )
            if msg.audio:
                await update_file_id_in_cache(url_id, media_type, msg.audio.file_id)

    except (FileTooLargeError, TelegramEntityTooLarge):
        logger.warning("File exceeds Telegram 50 MB limit for url_id=%s", url_id)
        await bot.send_message(
            chat_id,
            "❌ File is too large (Telegram Bot API limit is 50 MB). Try Audio format or a shorter clip.",
        )
    except Exception:
        logger.exception("Failed to process %s for url_id=%s", media_type, url_id)
        await bot.send_message(
            chat_id,
            "❌ Could not download media from this link. Make sure the link is public and supported.",
        )
    finally:
        _cleanup_temp_files(unique_prefix, filepath)
