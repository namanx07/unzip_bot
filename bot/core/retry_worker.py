"""
Retry Worker — background loop that retries failed uploads.
Scans for FAILED jobs with recoverable errors and re-attempts upload stage.
"""

import asyncio

from config.settings import settings
from core.states import JobState
from core.events import bus, Events
from utils.logger import get_logger

log = get_logger("retry_worker")

# Max retry attempts per job
MAX_RETRIES = 2
RETRY_INTERVAL = 60  # seconds between retry scans


class RetryWorker:
    """
    Background worker that periodically checks for
    retryable failed jobs and re-runs their upload stage.
    """

    def __init__(self, job_manager, storage_manager):
        self.job_manager = job_manager
        self.storage = storage_manager
        self._task: asyncio.Task | None = None
        self._retry_counts: dict[str, int] = {}  # job_id → attempt count

    def start(self):
        """Start the retry loop."""
        self._task = asyncio.create_task(self._loop())
        log.info("Retry worker started")

    async def stop(self):
        """Stop the retry loop."""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            log.info("Retry worker stopped")

    async def _loop(self):
        """Main retry loop."""
        while True:
            try:
                await self._scan_and_retry()
            except Exception as e:
                log.error(f"Retry scan error: {e}", exc_info=True)
            await asyncio.sleep(RETRY_INTERVAL)

    async def _scan_and_retry(self):
        """Scan for retryable jobs and attempt recovery."""
        for job_id in self.storage.list_jobs():
            # Skip active jobs
            if job_id in self.job_manager.active_jobs:
                continue

            meta = self.storage.load_meta(job_id)
            if not meta:
                continue

            # Only retry FAILED jobs that have extracted files
            if meta["state"] != JobState.FAILED.value:
                continue

            if meta.get("extracted_count", 0) == 0:
                continue  # nothing to upload

            # Check retry limit
            attempts = self._retry_counts.get(job_id, 0)
            if attempts >= MAX_RETRIES:
                continue

            # Check if extracted dir still exists
            extracted_dir = self.storage.extracted_dir(job_id)
            if not extracted_dir.exists() or not any(extracted_dir.iterdir()):
                continue

            # Attempt re-upload
            log.info(f"Retrying upload for job {job_id} (attempt {attempts + 1})")
            self._retry_counts[job_id] = attempts + 1

            try:
                success = await self.job_manager.retry_upload(
                    job_id=job_id,
                    chat_id=meta["user_id"],
                )
                if success:
                    log.info(f"Retry succeeded for job {job_id}")
                    self._retry_counts.pop(job_id, None)
                else:
                    log.warning(f"Retry failed for job {job_id}")
            except Exception as e:
                log.error(f"Retry error for job {job_id}: {e}")

    def reset_count(self, job_id: str):
        """Reset retry counter for a job."""
        self._retry_counts.pop(job_id, None)
