"""
Extract handler — receives archive files, password, and /done trigger.

This handler does NOT contain any extraction logic.
It delegates everything to the JobManager interface.
"""

from pyrogram import Client, filters
from pyrogram.types import Message

from bot.middleware.auth import private_only
from utils.logger import get_logger

log = get_logger("handler.extract")


def register(app: Client, job_manager, **_):
    """Register document receiver, /password, and /done handlers."""

    # ── Incoming archive file ──────────────────────────────────

    @app.on_message(filters.document & private_only)
    async def on_document(_client: Client, message: Message):
        """Receive a file and hand it to the job manager."""
        doc = message.document
        if not doc:
            return

        user_id = message.from_user.id
        filename = doc.file_name or "unknown"
        log.info(f"File received: {filename} | user={user_id} | size={doc.file_size}")

        # Check for a pending password set before job creation
        password = _pop_pending_password(job_manager, user_id)

        await job_manager.process_file(message, password=password)

    # ── /password <pwd> ────────────────────────────────────────

    @app.on_message(filters.command("password") & private_only)
    async def cmd_password(_client: Client, message: Message):
        """Set extraction password for active or next job."""
        parts = message.text.split(maxsplit=1)
        if len(parts) < 2 or not parts[1].strip():
            await message.reply("⚠️ Usage: `/password your_password`")
            return

        password = parts[1].strip()
        user_id = message.from_user.id

        # Try setting on active job first
        if job_manager.set_password(user_id, password):
            await message.reply("🔑 Password applied to active job.")
            log.info(f"Password set on active job | user={user_id}")
        else:
            # No active job — stash for next incoming file
            _store_pending_password(job_manager, user_id, password)
            await message.reply("🔑 Password saved. Send your archive now.")
            log.info(f"Password stashed for next job | user={user_id}")

    # ── /done — finalize multipart ─────────────────────────────

    @app.on_message(filters.command("done") & private_only)
    async def cmd_done(_client: Client, message: Message):
        """Signal that all multipart parts have been sent."""
        user_id = message.from_user.id
        chat_id = message.chat.id

        active = job_manager.get_active_job(user_id)
        if not active:
            await message.reply("📭 No active job.")
            return

        if active["state"] != "WAITING_PARTS":
            await message.reply("⏳ Current job isn't waiting for parts.")
            return

        log.info(f"/done received | user={user_id} | job={active['job_id']}")
        success = await job_manager.finalize_multipart(user_id, chat_id)
        if not success:
            await message.reply("❌ Extraction failed. Use /status for details.")


# ── Pending password helpers (no monkey-patching) ──────────────

_pending_passwords: dict[int, str] = {}


def _store_pending_password(job_manager, user_id: int, password: str):
    _pending_passwords[user_id] = password


def _pop_pending_password(job_manager, user_id: int) -> str | None:
    return _pending_passwords.pop(user_id, None)
