"""
Status & Cancel handlers — job visibility and abort.
"""

from pyrogram import Client, filters
from pyrogram.types import Message

from bot.middleware.auth import private_only
from utils.formatting import format_job_status
from utils.logger import get_logger

log = get_logger("handler.status")


def register(app: Client, job_manager, **_):
    """Register /status and /cancel handlers."""

    @app.on_message(filters.command("status") & private_only)
    async def cmd_status(_client: Client, message: Message):
        """Show active job state."""
        user_id = message.from_user.id
        meta = job_manager.get_active_job(user_id)

        if not meta:
            await message.reply("📭 No active job.")
            return

        await message.reply(format_job_status(meta))

    @app.on_message(filters.command("cancel") & private_only)
    async def cmd_cancel(_client: Client, message: Message):
        """Cancel the user's active job."""
        user_id = message.from_user.id

        if await job_manager.cancel_job(user_id):
            log.info(f"Job cancelled by user {user_id}")
            await message.reply("🛑 Job cancelled. Temp files will be cleaned up shortly.")
        else:
            await message.reply("📭 No active job to cancel.")
