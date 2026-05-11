"""
Bot Client — Pyrogram app initialization and handler wiring.

This module ONLY handles:
- Creating the Pyrogram client
- Registering handlers
- Catch-all for unauthorized users

It does NOT create core services (JobManager, StorageManager, etc.)
Those are injected from main.py.
"""

from pyrogram import Client, filters
from pyrogram.types import Message

from config.settings import settings
from bot.handlers import register_all
from bot.middleware.auth import authorized, send_rejection
from utils.logger import get_logger

log = get_logger("client")


class ExtractBot:
    """
    Thin wrapper around Pyrogram Client.
    Handles init, handler registration, and lifecycle.
    """

    def __init__(self, job_manager, cleanup_worker):
        self.app = Client(
            name="extractbot",
            api_id=settings.API_ID,
            api_hash=settings.API_HASH,
            bot_token=settings.BOT_TOKEN,
            workdir=str(settings.DATA_DIR),
        )
        self._job_manager = job_manager
        self._cleanup_worker = cleanup_worker

        self._register_handlers()
        self._register_catch_all()

        log.info("ExtractBot initialized")

    def _register_handlers(self):
        """Wire all handler modules with service dependencies."""
        register_all(
            self.app,
            job_manager=self._job_manager,
            cleanup_worker=self._cleanup_worker,
        )
        log.debug("All handlers registered")

    def _register_catch_all(self):
        """Reject unauthorized users — must be registered LAST."""
        @self.app.on_message(filters.private & ~authorized)
        async def _reject(_client: Client, message: Message):
            await send_rejection(message)

    async def start(self):
        """Start the Pyrogram client."""
        await self.app.start()
        me = await self.app.get_me()
        log.info(f"Bot online: @{me.username} (id={me.id})")

    async def stop(self):
        """Stop the Pyrogram client."""
        await self.app.stop()
        log.info("Bot stopped")
