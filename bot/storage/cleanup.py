"""
Cleanup Worker — async background loop that purges expired
and orphaned job directories.

Logs to cleanup.log via dedicated logger.
"""

import asyncio
from datetime import datetime, timezone

from config.settings import settings
from core.states import JobState
from core.events import bus, Events
from utils.filesystem import safe_delete, dir_size, file_count
from utils.formatting import format_size, format_duration
from utils.logger import setup_cleanup_logger, get_logger

log = get_logger("cleanup")


class CleanupWorker:
    """
    Background async task — periodically scans job directories
    and removes expired, failed, and orphaned ones.
    """

    def __init__(self, storage_manager, active_jobs: set):
        self.storage = storage_manager
        self.active_jobs = active_jobs
        self._task: asyncio.Task | None = None
        self._cleanup_log = setup_cleanup_logger()

    def start(self):
        """Start the background cleanup loop."""
        self._task = asyncio.create_task(self._loop())
        log.info(f"Cleanup worker started (interval={settings.CLEANUP_INTERVAL_SECONDS}s)")

    async def stop(self):
        """Gracefully stop the cleanup loop."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            log.info("Cleanup worker stopped")

    async def _loop(self):
        """Main loop — runs cleanup passes at configured interval."""
        while True:
            try:
                await self._run_cycle()
            except Exception as e:
                log.error(f"Cleanup cycle error: {e}", exc_info=True)
            await asyncio.sleep(settings.CLEANUP_INTERVAL_SECONDS)

    async def _run_cycle(self):
        """Single cleanup cycle — expired jobs + orphan directories."""
        now = datetime.now(timezone.utc)
        purged = 0

        # ── Expired jobs ──────────────────────────────────
        for job_id in self.storage.list_jobs():
            if job_id in self.active_jobs:
                continue

            meta = self.storage.load_meta(job_id)
            if meta is None:
                continue

            if self._should_purge(meta, now):
                purged += self._purge_job(job_id, meta)

        # ── Orphan directories (no metadata.json) ─────────
        for orphan_dir in self.storage.find_orphan_dirs():
            if safe_delete(orphan_dir):
                purged += 1
                self._cleanup_log.info(f"Purged orphan: {orphan_dir.name}")

        if purged:
            self._cleanup_log.info(f"Cycle complete: {purged} item(s) purged")

    def _should_purge(self, meta: dict, now: datetime) -> bool:
        """Determine if a job should be purged based on state and age."""
        state = meta.get("state")
        created_str = meta.get("created_at")

        if not created_str:
            return True

        try:
            created = datetime.fromisoformat(created_str)
        except ValueError:
            return True

        age = (now - created).total_seconds()

        # Cancelled / Cleaned → immediate
        if state in (JobState.CANCELLED.value, JobState.CLEANED.value):
            return True

        # Completed → accelerated
        if state == JobState.COMPLETED.value:
            return age > settings.DONE_CLEANUP_SECONDS

        # Failed → moderate
        if state == JobState.FAILED.value:
            return age > settings.FAILED_CLEANUP_SECONDS

        # All active states → hard TTL
        return age > settings.JOB_TTL_SECONDS

    def _purge_job(self, job_id: str, meta: dict) -> int:
        """Delete a job directory and log it. Returns 1 on success, 0 on failure."""
        job_dir = self.storage.job_dir(job_id)
        size = dir_size(job_dir)
        files = file_count(job_dir)

        if safe_delete(job_dir):
            self._cleanup_log.info(
                f"Purged: {job_id} | state={meta['state']} | "
                f"files={files} | freed={format_size(size)}"
            )
            return 1
        return 0

    async def force_cleanup(self) -> int:
        """Force-purge all non-active jobs. Returns count purged."""
        job_ids = self.storage.list_jobs()
        purged = 0

        await bus.emit(Events.CLEANUP_STARTED)

        for job_id in job_ids:
            if job_id in self.active_jobs:
                continue

            meta = self.storage.load_meta(job_id)
            purged += self._purge_job(job_id, meta or {"state": "UNKNOWN"})

        # Also purge orphans
        for orphan_dir in self.storage.find_orphan_dirs():
            if safe_delete(orphan_dir):
                purged += 1

        self._cleanup_log.info(f"Force cleanup: {purged} item(s) purged")
        return purged
