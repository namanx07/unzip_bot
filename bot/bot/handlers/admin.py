"""
Admin handlers — system maintenance commands.

These interact with job_manager and cleanup_worker interfaces only.
No direct storage or filesystem access from the handler layer.
"""

from pyrogram import Client, filters
from pyrogram.types import Message

from bot.middleware.auth import private_only
from utils.logger import get_logger

log = get_logger("handler.admin")


def register(app: Client, job_manager, cleanup_worker, **_):
    """Register /cleanup, /stats, and /logs handlers."""

    @app.on_message(filters.command("cleanup") & private_only)
    async def cmd_cleanup(_client: Client, message: Message):
        """Force-purge all non-active jobs."""
        msg = await message.reply("🧹 Running forced cleanup…")
        purged = await cleanup_worker.force_cleanup()
        await msg.edit_text(f"🧹 Done. Purged **{purged}** job(s).")
        log.info(f"Force cleanup: {purged} jobs purged")

    @app.on_message(filters.command("stats") & private_only)
    async def cmd_stats(_client: Client, message: Message):
        """Show server resource usage."""
        stats = job_manager.get_stats()
        text = (
            "📊 **System Stats**\n\n"
            f"📁 Jobs on disk: **{stats['total_jobs']}**\n"
            f"⚡ Active now: **{stats['active_jobs']}**\n"
            f"💾 Storage used: **{stats['storage_used']}**\n"
            f"💿 Disk free: **{stats['disk_free']}**"
        )
        await message.reply(text)

    @app.on_message(filters.command("logs") & private_only)
    async def cmd_logs(_client: Client, message: Message):
        """Send last N lines of bot.log as a message."""
        try:
            from config.settings import settings
            log_file = settings.LOG_DIR / "bot.log"

            if not log_file.exists():
                await message.reply("📄 No log file found.")
                return

            # Read last 30 lines
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
            tail = lines[-30:] if len(lines) > 30 else lines
            content = "\n".join(tail)

            if len(content) > 4000:
                content = content[-4000:]

            await message.reply(f"```\n{content}\n```")
        except Exception as e:
            await message.reply(f"❌ Failed to read logs: `{e}`")
