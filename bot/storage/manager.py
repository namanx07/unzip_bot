"""
Storage Manager — job directory lifecycle, path resolution,
metadata/metrics persistence, and path traversal protection.
"""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from config.settings import settings
from config.constants import (
    META_FILENAME, METRICS_FILENAME,
    DOWNLOADS_DIR, EXTRACTED_DIR, TEMP_DIR,
)
from core.states import JobState
from utils.filesystem import ensure_dir, disk_free_mb, dir_size, is_safe_path
from utils.logger import get_logger

log = get_logger("storage")


class StorageManager:
    """Manages per-job directory structure, metadata, and disk safety."""

    def __init__(self):
        self.base_dir = settings.DATA_DIR / "jobs"
        ensure_dir(self.base_dir)
        log.info(f"Storage initialized: {self.base_dir}")

    # ── Path resolution (with traversal guard) ─────────────────

    def job_dir(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id)

    def downloads_dir(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id / DOWNLOADS_DIR)

    def extracted_dir(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id / EXTRACTED_DIR)

    def temp_dir(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id / TEMP_DIR)

    def meta_path(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id / META_FILENAME)

    def metrics_path(self, job_id: str) -> Path:
        return self._safe(self.base_dir / job_id / METRICS_FILENAME)

    def _safe(self, path: Path) -> Path:
        """Enforce path stays within base_dir."""
        if not is_safe_path(self.base_dir, path):
            raise ValueError(f"Path traversal blocked: {path}")
        return path

    # ── Job creation ───────────────────────────────────────────

    def create_job(self, user_id: int) -> dict:
        """Create a new job with directory structure and initial metadata."""
        job_id = uuid.uuid4().hex[:12]

        # Create subdirectories
        ensure_dir(self.downloads_dir(job_id))
        ensure_dir(self.extracted_dir(job_id))
        ensure_dir(self.temp_dir(job_id))

        now = datetime.now(timezone.utc).isoformat()
        meta = {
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
        self.save_meta(job_id, meta)

        # Initialize empty metrics
        metrics = {
            "job_id": job_id,
            "download_bytes": 0,
            "download_duration_s": 0,
            "extraction_duration_s": 0,
            "upload_bytes": 0,
            "upload_duration_s": 0,
            "total_duration_s": 0,
        }
        self.save_metrics(job_id, metrics)

        log.info(f"Job created: {job_id} for user {user_id}")
        return meta

    # ── Metadata persistence ───────────────────────────────────

    def save_meta(self, job_id: str, meta: dict):
        """Write job metadata to disk."""
        meta["updated_at"] = datetime.now(timezone.utc).isoformat()
        path = self.meta_path(job_id)
        path.write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")

    def load_meta(self, job_id: str) -> dict | None:
        """Load job metadata. Returns None if missing/corrupt."""
        path = self.meta_path(job_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            log.error(f"Meta load failed [{job_id}]: {e}")
            return None

    # ── Metrics persistence ────────────────────────────────────

    def save_metrics(self, job_id: str, metrics: dict):
        """Write job metrics to disk."""
        path = self.metrics_path(job_id)
        path.write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")

    def load_metrics(self, job_id: str) -> dict | None:
        """Load job metrics. Returns None if missing."""
        path = self.metrics_path(job_id)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return None

    def update_metrics(self, job_id: str, **kwargs):
        """Merge key-value updates into existing metrics."""
        metrics = self.load_metrics(job_id) or {"job_id": job_id}
        metrics.update(kwargs)
        self.save_metrics(job_id, metrics)

    # ── Disk checks ────────────────────────────────────────────

    def check_disk_space(self, required_mb: float = 0) -> bool:
        """Check if enough disk space is available."""
        free = disk_free_mb(self.base_dir)
        threshold = max(settings.MIN_FREE_DISK_MB, required_mb)
        if free < threshold:
            log.warning(f"Low disk: {free:.0f} MB free, need {threshold:.0f} MB")
            return False
        return True

    def job_size(self, job_id: str) -> int:
        """Total size of a job directory in bytes."""
        return dir_size(self.job_dir(job_id))

    # ── Listing / querying ─────────────────────────────────────

    def list_jobs(self) -> list[str]:
        """List all job IDs on disk."""
        if not self.base_dir.exists():
            return []
        return [
            d.name for d in self.base_dir.iterdir()
            if d.is_dir() and (d / META_FILENAME).exists()
        ]

    def find_user_jobs(self, user_id: int, states: list[str] | None = None) -> list[dict]:
        """Find all jobs for a user, optionally filtered by state."""
        results = []
        for job_id in self.list_jobs():
            meta = self.load_meta(job_id)
            if meta and meta["user_id"] == user_id:
                if states is None or meta["state"] in states:
                    results.append(meta)
        return results

    def find_orphan_dirs(self) -> list[Path]:
        """Find job directories that have no valid metadata.json."""
        orphans = []
        if not self.base_dir.exists():
            return orphans
        for d in self.base_dir.iterdir():
            if d.is_dir() and not (d / META_FILENAME).exists():
                orphans.append(d)
        return orphans
