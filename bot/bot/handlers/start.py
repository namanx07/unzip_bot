"""
Start & Help handlers — entry point for new users.
"""

from pyrogram import Client, filters
from pyrogram.types import Message

from bot.middleware.auth import private_only


HELP_TEXT = """
🗜️ **ExtractBot** — Remote Archive Extraction

**Usage:**
1. Send an archive file (zip, rar, 7z, tar.gz…)
2. Bot extracts and re-uploads the contents

**Commands:**
• `/start` — This help message
• `/password <pwd>` — Set password before or during a job
• `/done` — Finalize multipart upload → start extraction
• `/status` — Current job state
• `/cancel` — Abort active job
• `/cleanup` — Force purge all finished jobs
• `/stats` — Server resource usage

**Multipart archives:**
Send all parts one by one → then `/done`

**Formats:**
ZIP · RAR · 7Z · TAR · GZ · BZ2 · XZ · ISO · CAB · LZ4 · ZST
Split archives · Password-protected archives
""".strip()


def register(app: Client, **_):
    """Register /start and /help handlers."""

    @app.on_message(filters.command(["start", "help"]) & private_only)
    async def cmd_start(_client: Client, message: Message):
        await message.reply(HELP_TEXT)
