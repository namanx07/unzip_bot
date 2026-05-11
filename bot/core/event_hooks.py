"""
Event Hooks — connects the event bus to logging, metrics, and side effects.
Registered once at startup.
"""

from core.events import bus, Events
from utils.logger import get_logger

log = get_logger("event_hooks")


def register_all_hooks():
    """Subscribe all event handlers. Called once from main.py."""

    @bus.on(Events.JOB_CREATED)
    async def on_job_created(job_id: str, user_id: int, **_):
        log.info(f"📦 Job created: {job_id} by user {user_id}")

    @bus.on(Events.DOWNLOAD_STARTED)
    async def on_download_started(job_id: str, file_name: str, **_):
        log.info(f"⬇️ Download started: {file_name} (job={job_id})")

    @bus.on(Events.DOWNLOAD_COMPLETED)
    async def on_download_completed(job_id: str, file_name: str, file_size: int = 0, **_):
        log.info(f"⬇️ Download done: {file_name} ({file_size} bytes) (job={job_id})")

    @bus.on(Events.EXTRACTION_STARTED)
    async def on_extraction_started(job_id: str, archive: str = "", **_):
        log.info(f"🔓 Extraction started: {archive} (job={job_id})")

    @bus.on(Events.EXTRACTION_COMPLETED)
    async def on_extraction_completed(job_id: str, file_count: int = 0, **_):
        log.info(f"🔓 Extraction done: {file_count} files (job={job_id})")

    @bus.on(Events.UPLOAD_STARTED)
    async def on_upload_started(job_id: str, file_count: int = 0, **_):
        log.info(f"☁️ Upload started: {file_count} files (job={job_id})")

    @bus.on(Events.UPLOAD_COMPLETED)
    async def on_upload_completed(job_id: str, uploaded: int = 0, skipped: int = 0, failed: int = 0, **_):
        log.info(f"☁️ Upload done: {uploaded} sent, {skipped} skipped, {failed} failed (job={job_id})")

    @bus.on(Events.JOB_FAILED)
    async def on_job_failed(job_id: str, error: str = "", **_):
        log.error(f"❌ Job failed: {job_id} — {error}")

    @bus.on(Events.JOB_CANCELLED)
    async def on_job_cancelled(job_id: str, **_):
        log.info(f"🛑 Job cancelled: {job_id}")

    @bus.on(Events.CLEANUP_STARTED)
    async def on_cleanup_started(**_):
        log.info("🧹 Cleanup cycle started")

    @bus.on(Events.STATE_CHANGED)
    async def on_state_changed(job_id: str, old_state: str = "", new_state: str = "", **_):
        log.debug(f"State: {old_state} → {new_state} (job={job_id})")

    log.info("Event hooks registered")
