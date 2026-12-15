import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Provide lightweight stub if yt_dlp is not installed in the test environment.
if "yt_dlp" not in sys.modules:
    yt_dlp_stub = types.ModuleType("yt_dlp")
    yt_dlp_stub.YoutubeDL = MagicMock()
    sys.modules["yt_dlp"] = yt_dlp_stub

from app import config  # noqa: E402
from app.database.models import Base, MediaCache  # noqa: E402
from app.handlers.callback import format_selection  # noqa: E402
from app.handlers.media import extract_url  # noqa: E402
from app.services import downloader  # noqa: E402


class TestConfigAndModels(unittest.TestCase):
    def test_get_token_raises_when_missing(self) -> None:
        with patch.dict(os.environ, {"TOKEN": ""}, clear=False):
            with self.assertRaises(ValueError):
                config.get_token()

        with patch.dict(os.environ, {"TOKEN": "123:abc"}, clear=False):
            self.assertEqual(config.get_token(), "123:abc")

    def test_media_cache_allows_multiple_formats_per_url_id(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)

        url_id = downloader.generate_url_id("https://example.com/video")
        with Session(engine) as session:
            session.add(MediaCache(url_id=url_id, raw_url="https://example.com/video", media_type="video"))
            session.add(MediaCache(url_id=url_id, raw_url="https://example.com/video", media_type="audio"))
            session.add(MediaCache(url_id=url_id, raw_url="https://example.com/video", media_type="photo"))
            session.commit()

            rows = session.query(MediaCache).filter_by(url_id=url_id).all()
            self.assertEqual(len(rows), 3)

        with Session(engine) as session:
            session.add(MediaCache(url_id=url_id, raw_url="https://example.com/video", media_type="video"))
            with self.assertRaises(IntegrityError):
                session.commit()


class TestUrlExtraction(unittest.TestCase):
    def test_extract_url_from_plain_text_and_sentence(self) -> None:
        msg1 = SimpleNamespace(text="https://youtube.com/watch?v=123", caption=None, entities=None, caption_entities=None)
        self.assertEqual(extract_url(msg1), "https://youtube.com/watch?v=123")

        msg2 = SimpleNamespace(text="Download this https://youtu.be/abc123!", caption=None, entities=None, caption_entities=None)
        self.assertEqual(extract_url(msg2), "https://youtu.be/abc123")

        msg3 = SimpleNamespace(text="hello world ftp://example.com", caption=None, entities=None, caption_entities=None)
        self.assertIsNone(extract_url(msg3))

    def test_extract_url_from_text_link_entity(self) -> None:
        entity = SimpleNamespace(type="text_link", url="https://vimeo.com/999")
        msg = SimpleNamespace(text="click here", caption=None, entities=[entity], caption_entities=None)
        self.assertEqual(extract_url(msg), "https://vimeo.com/999")


class TestDownloaderAndCallbacks(unittest.IsolatedAsyncioTestCase):
    async def test_cached_video_respects_send_as_document_flag(self) -> None:
        bot = MagicMock()
        bot.send_document = AsyncMock()
        bot.send_video = AsyncMock()

        cached_entry = SimpleNamespace(
            tg_file_id="doc_123",
            raw_url="https://example.com/v",
            send_as_document=True,
        )

        with patch.object(downloader, "get_cached_media", AsyncMock(return_value=cached_entry)):
            await downloader.download_and_send_media(bot, chat_id=42, url_id="u1", media_type="video")

        bot.send_document.assert_awaited_once_with(42, "doc_123")
        bot.send_video.assert_not_awaited()

    async def test_temp_file_cleaned_up_on_upload_error(self) -> None:
        bot = MagicMock()
        bot.send_video = AsyncMock(side_effect=RuntimeError("upload failed"))
        bot.send_document = AsyncMock(side_effect=RuntimeError("doc upload failed"))
        bot.send_message = AsyncMock()

        cached_entry = SimpleNamespace(
            tg_file_id=None,
            raw_url="https://example.com/v",
            send_as_document=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            fake_file = tmp_path / "u2_deadbeef.mp4"
            fake_file.write_bytes(b"video-bytes")

            with (
                patch.object(downloader, "DOWNLOADS_DIR", tmp_path),
                patch.object(downloader, "get_cached_media", AsyncMock(return_value=cached_entry)),
                patch.object(
                    downloader,
                    "_extract_media_sync",
                    return_value={"kind": "file", "filepath": str(fake_file)},
                ),
            ):
                await downloader.download_and_send_media(bot, chat_id=7, url_id="u2", media_type="video")

            self.assertFalse(fake_file.exists())
            bot.send_message.assert_awaited_once()

    async def test_oversized_file_not_uploaded_and_cleaned(self) -> None:
        bot = MagicMock()
        bot.send_video = AsyncMock()
        bot.send_message = AsyncMock()

        cached_entry = SimpleNamespace(
            tg_file_id=None,
            raw_url="https://example.com/big",
            send_as_document=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            big_file = tmp_path / "u3_big.mp4"
            big_file.write_bytes(b"0" * 100)

            with (
                patch.object(downloader, "DOWNLOADS_DIR", tmp_path),
                patch.object(downloader, "MAX_TELEGRAM_FILE_SIZE_BYTES", 50),
                patch.object(downloader, "get_cached_media", AsyncMock(return_value=cached_entry)),
                patch.object(
                    downloader,
                    "_extract_media_sync",
                    return_value={"kind": "file", "filepath": str(big_file)},
                ),
            ):
                await downloader.download_and_send_media(bot, chat_id=9, url_id="u3", media_type="video")

            self.assertFalse(big_file.exists())
            bot.send_video.assert_not_awaited()
            self.assertIn("50 MB", bot.send_message.call_args.args[1])

    async def test_callback_handles_missing_message(self) -> None:
        callback = MagicMock()
        callback.data = "video|abc"
        callback.message = None
        callback.answer = AsyncMock()

        await format_selection(callback, MagicMock())
        callback.answer.assert_awaited_once_with("Invalid request.", show_alert=True)


if __name__ == "__main__":
    unittest.main()
