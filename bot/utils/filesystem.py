"""
Safe filesystem operations — directory sizing, disk checks,
secure deletion, path validation.
"""

import os
import shutil
from pathlib import Path

from utils.logger import get_logger

log = get_logger("filesystem")


def ensure_dir(path: Path) -> Path:
    """Create directory and parents if missing. Returns the path."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def dir_size(path: Path) -> int:
    """Recursive total size of a directory in bytes."""
    if not path.exists():
        return 0
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def file_count(path: Path) -> int:
    """Count files recursively."""
    if not path.exists():
        return 0
    return sum(1 for f in path.rglob("*") if f.is_file())


def disk_free_mb(path: Path) -> float:
    """Free disk space in MB for the filesystem containing path."""
    target = path if path.exists() else path.parent
    usage = shutil.disk_usage(target)
    return usage.free / (1024 * 1024)


def safe_delete(path: Path) -> bool:
    """Delete a file or directory tree safely. Returns True on success."""
    try:
        if path.is_file() or path.is_symlink():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            return False
        log.debug(f"Deleted: {path}")
        return True
    except Exception as e:
        log.error(f"Delete failed [{path}]: {e}")
        return False


def list_files(path: Path) -> list[Path]:
    """List all files in a directory recursively, sorted."""
    if not path.exists():
        return []
    return sorted(f for f in path.rglob("*") if f.is_file())


def is_safe_path(base_dir: Path, target: Path) -> bool:
    """
    Verify target is within base_dir (prevents path traversal).
    Both paths are resolved to absolute before comparison.
    """
    try:
        resolved_base = base_dir.resolve()
        resolved_target = target.resolve()
        return str(resolved_target).startswith(str(resolved_base))
    except (OSError, ValueError):
        return False


def safe_join(base_dir: Path, *parts: str) -> Path | None:
    """
    Join path components and validate the result is within base_dir.
    Returns None if the resulting path escapes base_dir.
    """
    candidate = base_dir.joinpath(*parts)
    if is_safe_path(base_dir, candidate):
        return candidate
    log.warning(f"Path traversal blocked: {parts} under {base_dir}")
    return None


def temp_dir_valid(path: Path) -> bool:
    """Check if a temp directory exists and is writable."""
    if not path.exists():
        return False
    if not path.is_dir():
        return False
    test_file = path / ".write_test"
    try:
        test_file.write_text("ok", encoding="utf-8")
        test_file.unlink()
        return True
    except OSError:
        return False
