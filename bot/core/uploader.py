"""
Uploader — uploads extracted files back to Telegram.
Handles retries, size limits, and async-safe sequential upload.
No UI logic.
"""

import asyncio
from pathlib import Path
from typing import Callable, Awaitable, Optional

from pyrogram import Client
from pyrogram.errors import FloodWait

from config.constants import TELEGRAM_MAX_FILE_SIZE
from core.events import bus, Events
from utils.formatting import format_size
from utils.filesystem import list_files
from utils.logger import get_logger

log = get_logger("uploader")

ProgressCallback = Callable[[int, int, str], Awaitable[None]]


class UploadResult:
    """Structured upload result."""
    __slots__ = ("uploaded", "skipped", "failed", "total")

    def __init__(self):
        self.uploaded: int = 0
        self.skipped: int = 0
        self.failed: int = 0
        self.total: int = 0

    @property
    def success(self) -> bool:
        return self.failed == 0


class Uploader:
    """Uploads files from a directory to a Telegram chat."""

    def __init__(self, client: Client, max_retries: int = 3):
        self.client = client
        self.max_retries = max_retries

    async def upload_all(
        self,
        chat_id: int,
        source_dir: Path,
        job_id: str = "",
        progress_callback: ProgressCallback | None = None,
    ) -> UploadResult:
        """
        Upload all files from source_dir to chat_id.

        Args:
            chat_id: Telegram chat to upload to.
            source_dir: Directory containing files.
            job_id: For logging/event context.
            progress_callback: Optional (current_index, total, filename) callback.
        """
        files = list_files(source_dir)
        result = UploadResult()
        result.total = len(files)

        if not files:
            log.warning(f"[{job_id}] No files to upload")
            return result

        log.info(f"[{job_id}] Uploading {result.total} files")
        await bus.emit(Events.UPLOAD_STARTED, job_id=job_id, file_count=result.total)

        for i, file_path in enumerate(files, 1):
            rel_path = str(file_path.relative_to(source_dir))
            file_size = file_path.stat().st_size

            # Skip oversized files
            if file_size > TELEGRAM_MAX_FILE_SIZE:
                log.warning(f"[{job_id}] Skipped (too large): {rel_path}")
                result.skipped += 1
                continue

            # Skip empty files
            if file_size == 0:
                result.skipped += 1
                continue

            # Progress callback
            if progress_callback:
                try:
                    await progress_callback(i, result.total, rel_path)
                except Exception:
                    pass

            # Upload with retry
            ok = await self._upload_single(chat_id, file_path, rel_path, job_id)
            if ok:
                result.uploaded += 1
            else:
                result.failed += 1

        log.info(
            f"[{job_id}] Upload done: "
            f"{result.uploaded} sent, {result.skipped} skipped, {result.failed} failed"
        )

        await bus.emit(
            Events.UPLOAD_COMPLETED,
            job_id=job_id,
            uploaded=result.uploaded,
            skipped=result.skipped,
            failed=result.failed,
        )

        return result

    async def _upload_single(
        self,
        chat_id: int,
        file_path: Path,
        caption: str,
        job_id: str,
    ) -> bool:
        """Upload one file with FloodWait handling and exponential backoff."""
        for attempt in range(self.max_retries):
            try:
                await self.client.send_document(
                    chat_id=chat_id,
                    document=str(file_path),
                    caption=f"📄 `{caption}`",
                    force_document=True,
                )
                log.debug(f"[{job_id}] Uploaded: {caption}")
                return True

            except FloodWait as e:
                wait = e.value
                log.warning(f"[{job_id}] FloodWait {wait}s (attempt {attempt + 1})")
                await asyncio.sleep(wait)

            except Exception as e:
                log.error(f"[{job_id}] Upload error [{caption}]: {e}")
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)

        log.error(f"[{job_id}] Upload exhausted retries: {caption}")
        return False
