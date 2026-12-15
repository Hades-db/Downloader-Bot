<p align="center">
  <img src="banner.png" alt="Universal Downloader Bot Banner" width="100%">
</p>

<div align="center">

# 📥 Universal Asynchronous Media Downloader Telegram Bot

</div>

A high-performance, asynchronous Telegram bot designed to parse, extract, and stream media content (**Videos, Audio, and Photos**) from **any internet source** (YouTube, TikTok, VK, Pinterest, Reddit, etc.) directly into Telegram chats, backed by an ultra-fast SQLite caching layer.

<div align="center">

## 🎯 The Core Product Vision & Business Value

</div>

* **The Problem:** Content creators, SMM managers, and digital designers constantly need high-quality source files (videos, tracks, or high-res images/thumbnails) from various web platforms for research, repurposing, or editing. Relying on sketchy, ad-heavy web downloaders slows down production workflows and creates security vulnerabilities.
* **The Solution:** A unified, ad-free tool right inside Telegram. By dropping any valid URL, the user gets direct access to high-quality MP4/M4A streams or full-resolution photos. The bot automatically manages disk space and caches Telegram `file_id`s in SQLite.

<div align="center">

## 🛠️ Key Features & Technical Highlights

</div>

* **Universal Platform Architecture:** Driven by `yt-dlp` (with a direct HTTP / OpenGraph image fallback for photos), the bot supports thousands of streaming and social platforms out-of-the-box.
* **Smart Telegram File ID Caching:** Before downloading heavy media to the host server, the system queries `downloader.db` by `(url_id, media_type)`. If a file has been downloaded before, it is delivered **instantly** via Telegram's internal `tg_file_id` (supporting video, document fallback, audio, and photos), saving bandwidth, disk usage, and CPU cycles.
* **Non-Blocking Asynchronous Execution:** Built on `Aiogram 3.x` and async `SQLAlchemy`, while blocking `yt-dlp` extraction runs inside `asyncio.to_thread` so concurrent users do not block the event loop.
* **Safe Temp File Lifecycle & Size Checks:** Downloads use isolated per-job filenames, enforce Telegram's 50 MB Bot API upload limit before sending, and always clean up temporary files in `finally`.

<div align="center">

## 📂 Code Architecture

</div>

```text
Downloader-Bot/
├── .env.example
├── .gitignore
├── Dockerfile
├── LICENSE
├── README.md
├── banner.png
├── main.py
├── requirements.txt
│
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── ui_text.py
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   ├── db_manager.py
│   │   └── models.py
│   │
│   ├── handlers/
│   │   ├── __init__.py
│   │   ├── callback.py
│   │   ├── commands.py
│   │   └── media.py
│   │
│   ├── keyboards/
│   │   ├── __init__.py
│   │   └── inline.py
│   │
│   └── services/
│       ├── __init__.py
│       └── downloader.py
│
└── tests/
    └── test_bot.py
```

<div align="center">

## 🔌 Scaling & Automation Ideas (Roadmap)

</div>

This codebase can serve as a foundation for **n8n automation workflows** (note: subscription/tier tables are not yet included in `models.py` and are planned as an extension):
1. **Subscription & Paywall Hub:** Connect n8n webhooks to Stripe, PayPal, or crypto gateways to manage user tiers and daily limits.
2. **Automated Backup & Archive Grid:** Monitor download logs and archive popular media to AWS S3 or Google Drive.

<div align="center">

## 🚀 How to Run Locally

</div>

1. Clone the repository:
   ```bash
   git clone https://github.com/Hades-db/Downloader-Bot
   cd Downloader-Bot
   ```
2. Install system dependency `ffmpeg` (recommended for merging HD video + audio streams with `yt-dlp`).
3. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Create a `.env` file from `.env.example` and add your bot token:
   ```env
   TOKEN=YOUR_TELEGRAM_BOT_TOKEN
   ```
5. Launch the bot:
   ```bash
   python main.py
   ```

Or run with Docker (includes `ffmpeg` out of the box):
```bash
docker build -t downloader-bot .
docker run --env-file .env downloader-bot
```
