"""
Job Manager — orchestrates the full job lifecycle.

Responsibilities:
- Job creation with structured schema
- State machine with validated transitions
- Metadata persistence
- Pipeline coordination (download → detect → extract → upload)
- Event emission at each stage

This is the ONLY component that coordinates workers.
Workers never call each other directly.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pyrogram import Client
from pyrogram.types import Message

from config.settings import settings
from core.states import JobState, validate_transition
from core.events import bus, Events
from core.errors import (
    ExtractBotError, DownloadError, ExtractionError,
    ExtractionTimeoutError, UploadError, InvalidPasswordError,
    CorruptArchiveError, DiskSpaceError, classify_7z_error,
)
from core.downloader import Downloader
from core.extraction_engine import ExtractionEngine
from core.multipart import MultipartDetector
from core.uploader import Uploader
from core.process_manager import ProcessManager
from storage.manager import StorageManager
from utils.formatting import format_size
from utils.filesystem import dir_size, disk_free_mb
from utils.logger import get_logger, JobLogAdapter

log = get_logger("job_manager")


# ── Job Schema ─────────────────────────────────────────────────

def _new_job_meta(job_id: str, user_id: int) -> dict:
    """Create a fresh job metadata dict."""
    now = datetime.now(timezone.utc).isoformat()
    return {
        "job_id": job_id,
        "user_id": user_id,
        "state": JobState.QUEUED.value,
        "created_at": now,
        "updated_at": now,
        "password": None,
        "files": [],
        "multipart": False,
        "multipart_group": None,
        "error": None,
        "extracted_count": 0,
        "uploaded_count": 0,
        "skipped_count": 0,
    }


class JobManager:
    """Central orchestrator for all extraction jobs."""

    def __init__(self, client: Client, storage: StorageManager):
        self.client = client
        self.storage = storage

        # Workers
        self.process_mgr = ProcessManager()
        self.downloader = Downloader(client) if client else None
        self.extractor = ExtractionEngine(self.process_mgr)
        self.multipart = MultipartDetector()
        self.uploader = Uploader(client) if client else None

        # Tracking
        self.active_jobs: set[str] = set()
        self._lock = asyncio.Lock()

    def _wire_client(self, client: Client):
        """Late-bind the Pyrogram client (for deferred init)."""
        self.client = client
        self.downloader = Downloader(client)
        self.uploader = Uploader(client)

    # ── State Machine ──────────────────────────────────────────

    def _transition(self, meta: dict, target: JobState, error: str | None = None):
        """Validate and execute a state transition."""
        current = JobState(meta["state"])

        if not validate_transition(current, target):
            log.warning(
                f"Invalid transition: {current.value} → {target.value} "
                f"(job={meta['job_id']})"
            )
            return

        meta["state"] = target.value
        meta["updated_at"] = datetime.now(timezone.utc).isoformat()
        if error:
            meta["error"] = error
        self.storage.save_meta(meta["job_id"], meta)

        log.debug(f"[{meta['job_id']}] {current.value} → {target.value}")

    # ── Job Guards ─────────────────────────────────────────────

    def has_active_job(self, user_id: int) -> bool:
        active = [s.value for s in JobState.active_states()]
        return len(self.storage.find_user_jobs(user_id, states=active)) > 0

    def get_active_job(self, user_id: int) -> dict | None:
        active = [s.value for s in JobState.active_states()]
        jobs = self.storage.find_user_jobs(user_id, states=active)
        return jobs[0] if jobs else None

    # ── Entry Point ────────────────────────────────────────────

    async def process_file(self, message: Message, password: str | None = None):
        """Handle an incoming archive file from the bot layer."""
        user_id = message.from_user.id
        doc = message.document

        if not doc:
            return

        # Multipart: add to existing waiting job
        active = self.get_active_job(user_id)
        if active and active["state"] == JobState.WAITING_PARTS.value:
            await self._add_part(active, message)
            return

        # Reject if already busy
        if active:
            await message.reply("⏳ You have an active job. Wait or /cancel.")
            return

        # Disk check
        est_mb = (doc.file_size or 0) / (1024 * 1024) * 2.5
        if not self.storage.check_disk_space(est_mb):
            await message.reply("❌ Server disk space too low.")
            return

        # Create job
        meta = self.storage.create_job(user_id)
        job_id = meta["job_id"]

        if password:
            meta["password"] = password
            self.storage.save_meta(job_id, meta)

        await bus.emit(Events.JOB_CREATED, job_id=job_id, user_id=user_id)
        asyncio.create_task(self._pipeline(meta, message))

    # ── Main Pipeline ──────────────────────────────────────────

    async def _pipeline(self, meta: dict, message: Message):
        """Full pipeline: download → multipart check → extract → upload."""
        job_id = meta["job_id"]
        chat_id = message.chat.id
        jlog = JobLogAdapter(log, {"job_id": job_id})

        self.active_jobs.add(job_id)
        status = await message.reply("⏳ **Starting job…**")

        try:
            # ── DOWNLOAD ──
            self._transition(meta, JobState.DOWNLOADING)
            await status.edit_text("⬇️ **Downloading…**")

            dl = await self.downloader.download(
                message=message,
                dest_dir=self.storage.downloads_dir(job_id),
                job_id=job_id,
            )
            if not dl.success:
                raise RuntimeError(f"Download failed: {dl.error}")

            meta["files"].append({
                "name": dl.file_name,
                "size": dl.file_size,
                "file_id": message.document.file_id,
            })

            # ── MULTIPART CHECK ──
            group = self.multipart.register(meta["user_id"], dl.file_name)
            if group:
                meta["multipart"] = True
                meta["multipart_group"] = group.base_name
                self._transition(meta, JobState.WAITING_PARTS)
                await status.edit_text(
                    f"📦 **Multipart detected** (`{group.base_name}`)\n"
                    f"Parts: {group.count}\n\n"
                    "Send remaining parts → then /done"
                )
                return

            # ── EXTRACT ──
            archive_path = dl.path
            await self._do_extract(meta, archive_path, status, jlog)

            # ── UPLOAD ──
            await self._do_upload(meta, chat_id, status, jlog)

        except Exception as e:
            jlog.error(f"Pipeline error: {e}", exc_info=True)
            self._transition(meta, JobState.FAILED, str(e))
            await bus.emit(Events.JOB_FAILED, job_id=job_id, error=str(e))
            try:
                await status.edit_text(f"❌ **Error:** `{e}`")
            except Exception:
                pass
        finally:
            self.active_jobs.discard(job_id)

    # ── Multipart Handling ─────────────────────────────────────

    async def _add_part(self, meta: dict, message: Message):
        """Download and register an additional multipart part."""
        job_id = meta["job_id"]
        status = await message.reply("⬇️ **Downloading part…**")

        dl = await self.downloader.download(
            message=message,
            dest_dir=self.storage.downloads_dir(job_id),
            job_id=job_id,
        )

        if not dl.success:
            await status.edit_text(f"❌ Part download failed: `{dl.error}`")
            return

        meta["files"].append({
            "name": dl.file_name,
            "size": dl.file_size,
            "file_id": message.document.file_id,
        })
        self.storage.save_meta(job_id, meta)

        group = self.multipart.register(meta["user_id"], dl.file_name)
        count = group.count if group else len(meta["files"])

        await status.edit_text(
            f"📦 Part received: `{dl.file_name}`\n"
            f"Total: {count}\n"
            "Send more or /done"
        )

    async def finalize_multipart(self, user_id: int, chat_id: int) -> bool:
        """Called by /done — trigger extraction of assembled multipart."""
        meta = self.get_active_job(user_id)
        if not meta or meta["state"] != JobState.WAITING_PARTS.value:
            return False

        job_id = meta["job_id"]
        jlog = JobLogAdapter(log, {"job_id": job_id})
        self.active_jobs.add(job_id)

        status = await self.client.send_message(chat_id, "⚙️ **Processing multipart…**")

        try:
            dl_dir = self.storage.downloads_dir(job_id)
            base = meta.get("multipart_group", "")
            group = self.multipart.get_group(user_id, base)

            # Validate completeness
            if group:
                complete, missing = self.multipart.validate_completeness(dl_dir, group)
                if not complete:
                    await status.edit_text(
                        f"⚠️ Missing parts: `{'`, `'.join(missing)}`\n"
                        "Send them or /done to try anyway."
                    )

                archive = self.multipart.resolve_main_entry(dl_dir, group)
            else:
                files = sorted(dl_dir.iterdir())
                archive = files[0] if files else None

            if not archive:
                raise RuntimeError("No main archive entry found")

            await self._do_extract(meta, archive, status, jlog)
            await self._do_upload(meta, chat_id, status, jlog)

            self.multipart.remove_group(user_id, base)
            return True

        except Exception as e:
            jlog.error(f"Multipart error: {e}", exc_info=True)
            self._transition(meta, JobState.FAILED, str(e))
            await bus.emit(Events.JOB_FAILED, job_id=job_id, error=str(e))
            try:
                await status.edit_text(f"❌ **Error:** `{e}`")
            except Exception:
                pass
            return False
        finally:
            self.active_jobs.discard(job_id)

    # ── Pipeline Stages ────────────────────────────────────────

    async def _do_extract(self, meta: dict, archive: Path, status, jlog):
        """Run extraction stage."""
        job_id = meta["job_id"]
        self._transition(meta, JobState.EXTRACTING)
        await status.edit_text(f"🔓 **Extracting** `{archive.name}`…")

        result = await self.extractor.extract(
            archive_path=archive,
            output_dir=self.storage.extracted_dir(job_id),
            job_id=job_id,
            password=meta.get("password"),
        )

        if not result.success:
            error_msg = result.message
            if result.timed_out:
                error_msg = "Extraction timed out"
            self._transition(meta, JobState.FAILED, error_msg)
            await status.edit_text(f"❌ **Extraction failed**\n`{error_msg}`")
            raise RuntimeError(error_msg)

        meta["extracted_count"] = result.file_count
        self.storage.save_meta(job_id, meta)
        jlog.info(f"Extracted {result.file_count} files")

    async def _do_upload(self, meta: dict, chat_id: int, status, jlog):
        """Run upload stage."""
        job_id = meta["job_id"]
        self._transition(meta, JobState.UPLOADING)
        await status.edit_text("☁️ **Uploading…**")

        async def _progress(current: int, total: int, filename: str):
            try:
                await status.edit_text(f"☁️ **Uploading** ({current}/{total})\n`{filename}`")
            except Exception:
                pass

        result = await self.uploader.upload_all(
            chat_id=chat_id,
            source_dir=self.storage.extracted_dir(job_id),
            job_id=job_id,
            progress_callback=_progress,
        )

        meta["uploaded_count"] = result.uploaded
        meta["skipped_count"] = result.skipped
        self._transition(meta, JobState.COMPLETED)

        await status.edit_text(
            f"✅ **Done!**\n"
            f"📂 Extracted: {meta['extracted_count']}\n"
            f"☁️ Uploaded: {result.uploaded}\n"
            f"⏭️ Skipped: {result.skipped}\n"
            f"🗑️ Auto-cleanup in ~{settings.DONE_CLEANUP_SECONDS // 60} min"
        )
        jlog.info(f"Complete: {result.uploaded} uploaded, {result.skipped} skipped")

    # ── User Actions ───────────────────────────────────────────

    async def cancel_job(self, user_id: int) -> bool:
        """Cancel the user's active job. Kills any running extraction."""
        meta = self.get_active_job(user_id)
        if not meta:
            return False

        job_id = meta["job_id"]
        self._transition(meta, JobState.CANCELLED)
        self.active_jobs.discard(job_id)

        # Kill extraction subprocess if running
        await self.extractor.kill_extraction(job_id)

        await bus.emit(Events.JOB_CANCELLED, job_id=job_id)
        log.info(f"Job {job_id} cancelled by user {user_id}")
        return True

    def set_password(self, user_id: int, password: str) -> bool:
        """Set password on user's active job."""
        meta = self.get_active_job(user_id)
        if not meta:
            return False
        meta["password"] = password
        self.storage.save_meta(meta["job_id"], meta)
        return True

    def get_stats(self) -> dict:
        """System stats for admin handler."""
        job_ids = self.storage.list_jobs()
        total = dir_size(self.storage.base_dir)
        free = disk_free_mb(self.storage.base_dir)
        return {
            "total_jobs": len(job_ids),
            "active_jobs": len(self.active_jobs),
            "storage_used": format_size(total),
            "disk_free": f"{free:.0f} MB",
        }

    # ── Queue Worker Interface ─────────────────────────────────

    async def execute_pipeline(self, job_id: str, message: Message, chat_id: int):
        """
        Execute the full pipeline for a pre-created job.
        Called by QueueWorker — separates submission from execution.
        """
        meta = self.storage.load_meta(job_id)
        if not meta:
            raise ExtractBotError(f"Job not found: {job_id}", job_id=job_id)

        await self._pipeline(meta, message)

    # ── Retry Worker Interface ─────────────────────────────────

    async def retry_upload(self, job_id: str, chat_id: int) -> bool:
        """
        Re-attempt the upload stage for a failed job.
        Called by RetryWorker.
        """
        meta = self.storage.load_meta(job_id)
        if not meta:
            return False

        if meta.get("extracted_count", 0) == 0:
            return False

        jlog = JobLogAdapter(log, {"job_id": job_id})
        self.active_jobs.add(job_id)

        try:
            self._transition(meta, JobState.UPLOADING)

            result = await self.uploader.upload_all(
                chat_id=chat_id,
                source_dir=self.storage.extracted_dir(job_id),
                job_id=job_id,
            )

            if result.failed > 0:
                raise UploadError(
                    f"{result.failed} files failed to upload",
                    job_id=job_id,
                    failed_files=[],
                )

            meta["uploaded_count"] = result.uploaded
            meta["skipped_count"] = result.skipped
            self._transition(meta, JobState.COMPLETED)
            jlog.info(f"Retry upload succeeded: {result.uploaded} files")
            return True

        except ExtractBotError as e:
            self._transition(meta, JobState.FAILED, e.message)
            jlog.error(f"Retry upload failed: {e}")
            return False
        except Exception as e:
            self._transition(meta, JobState.FAILED, str(e))
            jlog.error(f"Retry upload error: {e}")
            return False
        finally:
            self.active_jobs.discard(job_id)

