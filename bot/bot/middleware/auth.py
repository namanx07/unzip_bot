"""
Auth Middleware — Pyrogram filter that gates all access to whitelisted users.
"""

from pyrogram import filters
from pyrogram.types import Message

from config.settings import settings
from utils.logger import get_logger

log = get_logger("auth")


async def _auth_predicate(_, __, message: Message) -> bool:
    """Filter predicate: returns True only for authorized users."""
    user = message.from_user
    if not user:
        return False

    # No whitelist configured = dev/open mode
    if not settings.AUTHORIZED_USERS:
        return True

    return user.id in settings.AUTHORIZED_USERS


# ── Reusable filter instances ────────────────────────────────

authorized = filters.create(_auth_predicate, name="AuthorizedUser")
"""Apply to any handler: @app.on_message(filters.command("x") & authorized)"""

private_only = filters.private & authorized
"""Shorthand: private chat + authorized user."""


async def send_rejection(message: Message):
    """Send access denied response. Called by catch-all handler."""
    uid = message.from_user.id if message.from_user else "unknown"
    log.warning(f"Rejected unauthorized user: {uid}")
    await message.reply("🔒 **Access denied.** This bot is private.")
