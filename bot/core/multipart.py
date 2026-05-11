"""
Multipart Detector — identifies, groups, and validates split archives.
Supports .z01, .part1.rar, .7z.001, .001 and old-style .r00 schemes.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

from utils.logger import get_logger

log = get_logger("multipart")


# ── Detection patterns ─────────────────────────────────────────
# (regex, group_name_for_base, main_entry_suffix)

_PATTERNS = [
    # .z01, .z02 ... main = .zip
    (re.compile(r"^(?P<base>.+)\.(z\d{2})$", re.I), "base", ".zip"),
    # .part1.rar, .part2.rar ... main = .part1.rar
    (re.compile(r"^(?P<base>.+)\.part\d+\.rar$", re.I), "base", ".part1.rar"),
    # .7z.001, .7z.002 ... main = .7z.001
    (re.compile(r"^(?P<base>.+\.7z)\.\d{3}$", re.I), "base", ".7z.001"),
    # .001, .002 (generic split) ... main = .001
    (re.compile(r"^(?P<base>.+)\.\d{3}$", re.I), "base", ".001"),
    # .r00, .r01 ... main = .rar (old RAR)
    (re.compile(r"^(?P<base>.+)\.(r\d{2})$", re.I), "base", ".rar"),
]


@dataclass
class PartInfo:
    """Detection result for a single filename."""
    is_multipart: bool = False
    base_name: str = ""
    main_suffix: str = ""


@dataclass
class PartGroup:
    """Tracks all parts of a multipart archive."""
    base_name: str
    main_suffix: str
    parts: list[str] = field(default_factory=list)
    main_entry: str | None = None

    def add(self, filename: str):
        """Register a part. Auto-detects if this is the main entry."""
        if filename not in self.parts:
            self.parts.append(filename)
        if filename.lower().endswith(self.main_suffix.lower()):
            self.main_entry = filename

    @property
    def count(self) -> int:
        return len(self.parts)

    @property
    def has_main_entry(self) -> bool:
        return self.main_entry is not None


class MultipartDetector:
    """Detects and groups multipart archive files per user."""

    def __init__(self):
        self._groups: dict[str, PartGroup] = {}  # key = "uid:base"

    @staticmethod
    def detect(filename: str) -> PartInfo:
        """Check if a filename matches any multipart pattern."""
        for pattern, group_key, main_suffix in _PATTERNS:
            m = pattern.match(filename)
            if m:
                return PartInfo(
                    is_multipart=True,
                    base_name=m.group(group_key),
                    main_suffix=main_suffix,
                )
        return PartInfo()

    def register(self, user_id: int, filename: str) -> PartGroup | None:
        """
        Register a file as a multipart part.
        Returns the PartGroup if multipart, None if single file.
        """
        info = self.detect(filename)
        if not info.is_multipart:
            return None

        key = f"{user_id}:{info.base_name}"

        if key not in self._groups:
            self._groups[key] = PartGroup(
                base_name=info.base_name,
                main_suffix=info.main_suffix,
            )

        group = self._groups[key]
        group.add(filename)
        log.info(f"Part registered: {filename} → {key} (total={group.count})")
        return group

    def get_group(self, user_id: int, base_name: str) -> PartGroup | None:
        """Retrieve a group by user + base name."""
        return self._groups.get(f"{user_id}:{base_name}")

    def remove_group(self, user_id: int, base_name: str):
        """Remove a completed/cancelled group."""
        self._groups.pop(f"{user_id}:{base_name}", None)

    def resolve_main_entry(self, download_dir: Path, group: PartGroup) -> Path | None:
        """
        Find the main entry file in the download directory.
        Tries: explicit main → suffix match → first part fallback.
        """
        # 1. Explicit main entry
        if group.main_entry:
            p = download_dir / group.main_entry
            if p.exists():
                return p

        # 2. Suffix match
        suffix = group.main_suffix.lower()
        for f in download_dir.iterdir():
            if f.is_file() and f.name.lower().endswith(suffix):
                return f

        # 3. First part fallback
        for part_name in group.parts:
            p = download_dir / part_name
            if p.exists():
                return p

        log.warning(f"No main entry found for: {group.base_name}")
        return None

    def validate_completeness(self, download_dir: Path, group: PartGroup) -> tuple[bool, list[str]]:
        """
        Check if all registered parts exist on disk.
        Returns (all_present, list_of_missing).
        """
        missing = []
        for part_name in group.parts:
            if not (download_dir / part_name).exists():
                missing.append(part_name)

        return len(missing) == 0, missing
