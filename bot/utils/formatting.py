"""
Formatting helpers — human-readable sizes, durations,
progress bars, and Telegram-safe message builders.
"""

import time


# ── Progress bar characters ────────────────────────────────────
_FILL = "█"
_EMPTY = "░"


def format_size(size_bytes: int) -> str:
    """Human-readable file size."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.1f} KB"
    elif size_bytes < 1024 ** 3:
        return f"{size_bytes / 1024 ** 2:.1f} MB"
    else:
        return f"{size_bytes / 1024 ** 3:.2f} GB"


def format_duration(seconds: float) -> str:
    """Human-readable duration."""
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    elif seconds < 60:
        return f"{seconds:.1f}s"
    elif seconds < 3600:
        m, s = divmod(int(seconds), 60)
        return f"{m}m {s}s"
    else:
        h, remainder = divmod(int(seconds), 3600)
        m, s = divmod(remainder, 60)
        return f"{h}h {m}m"


def progress_bar(current: int, total: int, width: int = 20) -> str:
    """Text-based progress bar."""
    if total == 0:
        return f"[{_EMPTY * width}] 0%"
    pct = min(current / total, 1.0)
    filled = int(width * pct)
    return f"[{_FILL * filled}{_EMPTY * (width - filled)}] {pct * 100:.1f}%"


def format_progress(current: int, total: int, label: str = "") -> str:
    """Full progress message with bar and size info."""
    bar = progress_bar(current, total)
    size = f"{format_size(current)} / {format_size(total)}"
    parts = [p for p in [label, bar, size] if p]
    return "\n".join(parts)


def format_job_status(meta: dict) -> str:
    """Format job metadata into a Telegram-safe status message."""
    state = meta.get("state", "UNKNOWN")
    job_id = meta.get("job_id", "???")[:8]
    files = len(meta.get("files", []))
    extracted = meta.get("extracted_count", 0)
    uploaded = meta.get("uploaded_count", 0)
    skipped = meta.get("skipped_count", 0)
    error = meta.get("error")

    lines = [
        f"📦 **Job** `{job_id}`",
        f"📊 **State:** `{state}`",
        f"📁 **Files received:** {files}",
        f"📂 **Extracted:** {extracted}",
        f"☁️ **Uploaded:** {uploaded}",
    ]

    if skipped:
        lines.append(f"⏭️ **Skipped:** {skipped}")
    if error:
        lines.append(f"❌ **Error:** `{truncate(error, 200)}`")

    return "\n".join(lines)


def truncate(text: str, max_len: int = 200) -> str:
    """Truncate text with ellipsis if too long."""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def escape_md(text: str) -> str:
    """Escape special Markdown V2 characters for Telegram."""
    special = r"_*[]()~`>#+-=|{}.!"
    for ch in special:
        text = text.replace(ch, f"\\{ch}")
    return text


class ProgressThrottle:
    """Throttle progress updates to avoid Telegram rate limits."""

    def __init__(self, interval: float = 3.0):
        self.interval = interval
        self._last = 0.0

    def should_update(self) -> bool:
        now = time.monotonic()
        if now - self._last >= self.interval:
            self._last = now
            return True
        return False

    def reset(self):
        self._last = 0.0
