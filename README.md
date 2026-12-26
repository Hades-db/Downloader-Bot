<p align="center"><img src="banner.svg" alt="Downloader-Bot: send a link, get a video, audio or photo in Telegram. A cat peeks out of a box." width="100%"></p>

# Downloader-Bot

A Telegram bot that turns a link into a file. Send it a link from YouTube, TikTok, VK, Pinterest, Reddit or another site, choose video, audio or photo, and the file arrives right in the chat.

## ✨ What it does

* **Works with many sites.** Downloads go through [yt-dlp](https://github.com/yt-dlp/yt-dlp). For photos there is a fallback: a direct image link or the page's preview picture.
* **Remembers files.** If someone has already asked for the same link, the bot sends the saved Telegram file at once, without a new download.
* **Serves several people at a time.** A long download does not block the others.
* **Cleans up.** Temporary files are deleted after sending, even if something went wrong.

Telegram does not let bots send files over **50 MB**. If a video is larger, the bot suggests audio or a shorter clip.

## 🚀 How to run

You need a bot token from [@BotFather](https://t.me/BotFather).

1. Get the code:
   ```bash
   git clone https://github.com/Hades-db/Downloader-Bot
   cd Downloader-Bot
   ```
2. Create the settings file and put your token into `TOKEN`:
   ```bash
   cp .env.example .env
   ```
3. Start with Docker, `ffmpeg` is already inside:
   ```bash
   docker build -t downloader-bot .
   docker run --env-file .env downloader-bot
   ```

Or without Docker. Install `ffmpeg` first, it joins video and sound:

```bash
pip install -r requirements.txt
python main.py
```

Tests:

```bash
python -m unittest discover -s tests
```

## 📂 Structure

```text
Downloader-Bot/
├── main.py                 # start
├── app/
│   ├── config.py           # settings from .env
│   ├── ui_text.py          # bot messages
│   ├── database/           # users and saved files (SQLite)
│   ├── handlers/           # links, buttons and commands
│   ├── keyboards/          # format choice
│   └── services/           # downloading and sending
├── tests/
└── Dockerfile
```

## 🗺️ Ideas

* Subscriptions and daily limits, with payments connected through n8n.
* An archive of popular files in S3 or Google Drive.

**Built with** Python, aiogram 3, yt-dlp and SQLAlchemy. **License:** [MIT](LICENSE).
