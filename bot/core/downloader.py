"""
Downloader — downloads Telegram files to local disk.
Pure download abstraction. No bot logic.
"""

from pathlib import Path
from typing import Callable, Awaitable, Optional

from pyrogram import Client
from pyrogram.types import Message

from core.events import bus, Events
from utils.logger import get_logger

log = get_logger("downloader")

# Progress callback type: (current_bytes, total_bytes) → None
ProgressCallback = Callable[[int, int], Awaitable[None]]


class DownloadResult:
    """Structured download result."""
    __slots__ = ("success", "path", "file_name", "file_size", "error")

    def __init__(
        self,
        success: bool,
        path: Path | None = None,
        file_name: str = "",
        file_size: int = 0,
        error: str | None = None,
    ):
        self.success = success
        self.path = path
        self.file_name = file_name
        self.file_size = file_size
        self.error = error


class Downloader:
    """Downloads files from Telegram to a destination directory."""

    def __init__(self, client: Client):
        self.client = client

    async def download(
        self,
        message: Message,
        dest_dir: Path,
        job_id: str = "",
        progress_callback: ProgressCallback | None = None,
    ) -> DownloadResult:
        """
        Download a document attachment to dest_dir.

        Args:
            message: Telegram message with a document.
            dest_dir: Target directory (must exist).
            job_id: For logging/event context.
            progress_callback: Optional async callback for progress updates.

        Returns:
            DownloadResult with path and metadata.
        """
        doc = message.document
        if not doc:
            return DownloadResult(success=False, error="No document in message")

        file_name = doc.file_name or f"file_{doc.file_id[:8]}"
        file_size = doc.file_size or 0
        dest_path = dest_dir / file_name

        # Validate destination
        if not dest_dir.exists():
            return DownloadResult(success=False, error=f"Dest dir missing: {dest_dir}")

        log.info(f"[{job_id}] Downloading: {file_name} ({file_size} bytes)")
        await bus.emit(Events.DOWNLOAD_STARTED, job_id=job_id, file_name=file_name)

        # Build pyrogram progress wrapper
        async def _progress(current: int, total: int):
            if progress_callback:
                await progress_callback(current, total)

        try:
            result_path = await self.client.download_media(
                message=message,
                file_name=str(dest_path),
                progress=_progress,
            )

            if not result_path:
                return DownloadResult(
                    success=False,
                    file_name=file_name,
                    error="download_media returned None",
                )

            final_path = Path(result_path)

            # Verify file landed correctly
            if not final_path.exists():
                return DownloadResult(
                    success=False,
                    file_name=file_name,
                    error="File missing after download",
                )

            actual_size = final_path.stat().st_size
            log.info(f"[{job_id}] Downloaded: {final_path.name} ({actual_size} bytes)")

            await bus.emit(
                Events.DOWNLOAD_COMPLETED,
                job_id=job_id,
                file_name=file_name,
                file_size=actual_size,
            )

            return DownloadResult(
                success=True,
                path=final_path,
                file_name=final_path.name,
                file_size=actual_size,
            )

        except Exception as e:
            log.error(f"[{job_id}] Download failed: {e}", exc_info=True)
            return DownloadResult(
                success=False,
                file_name=file_name,
                error=str(e),
            )
