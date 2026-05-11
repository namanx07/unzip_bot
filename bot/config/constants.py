"""
Static constants — archive extensions, size limits, format mappings.
Job states live in core/states.py — NOT here.
"""

import re

# ── Archive Extensions (case-insensitive) ──────────────────────

ARCHIVE_EXTENSIONS = frozenset({
    ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz",
    ".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tbz2",
    ".iso", ".cab", ".lzma", ".lz4", ".zst",
})

# ── Multipart Detection Patterns ──────────────────────────────
# Each: (compiled_regex, base_group_name, main_entry_suffix)

MULTIPART_PATTERNS = [
    (re.compile(r"^(?P<base>.+)\.(z\d{2})$", re.I), "base", ".zip"),
    (re.compile(r"^(?P<base>.+)\.part\d+\.rar$", re.I), "base", ".part1.rar"),
    (re.compile(r"^(?P<base>.+\.7z)\.\d{3}$", re.I), "base", ".7z.001"),
    (re.compile(r"^(?P<base>.+)\.\d{3}$", re.I), "base", ".001"),
    (re.compile(r"^(?P<base>.+)\.(r\d{2})$", re.I), "base", ".rar"),
]

# ── Telegram Limits ────────────────────────────────────────────

TELEGRAM_MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024  # 2 GB

# ── 7z Exit Codes ──────────────────────────────────────────────

SEVENZ_EXIT_CODES = {
    0: "OK",
    1: "Warning (non-fatal)",
    2: "Fatal error",
    7: "Command line error",
    8: "Not enough memory",
    255: "User stopped the process",
}

# ── Job Metadata Keys ─────────────────────────────────────────

META_FILENAME = "metadata.json"
METRICS_FILENAME = "metrics.json"
DOWNLOADS_DIR = "downloads"
EXTRACTED_DIR = "extracted"
TEMP_DIR = "temp"
