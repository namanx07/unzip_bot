"""
Validators — reusable validation helpers for archives,
multipart sets, sizes, and passwords.
"""

from dataclasses import dataclass, field
from pathlib import Path

from config.constants import ARCHIVE_EXTENSIONS, TELEGRAM_MAX_FILE_SIZE
from config.settings import settings


@dataclass
class ValidationResult:
    """Structured validation result."""
    valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, msg: str):
        self.errors.append(msg)
        self.valid = False

    def add_warning(self, msg: str):
        self.warnings.append(msg)

    @property
    def message(self) -> str:
        """Human-readable summary."""
        parts = []
        if self.errors:
            parts.append("Errors: " + "; ".join(self.errors))
        if self.warnings:
            parts.append("Warnings: " + "; ".join(self.warnings))
        return " | ".join(parts) if parts else "OK"


def validate_archive(filename: str, file_size: int = 0) -> ValidationResult:
    """
    Validate an incoming file as a supported archive.

    Checks:
    - Extension is recognized
    - Size is within Telegram limit
    - Size doesn't exceed max job size
    """
    result = ValidationResult(valid=True)

    # Extension check
    name_lower = filename.lower()
    has_valid_ext = any(name_lower.endswith(ext) for ext in ARCHIVE_EXTENSIONS)

    if not has_valid_ext:
        # Could still be a multipart part (.z01, .part2.rar, etc.)
        # Don't reject — just warn
        result.add_warning(f"Unrecognized extension: {filename}")

    # Size checks
    if file_size > TELEGRAM_MAX_FILE_SIZE:
        result.add_error(f"File exceeds Telegram 2GB limit ({file_size} bytes)")

    max_bytes = settings.MAX_JOB_SIZE_MB * 1024 * 1024
    if file_size > max_bytes:
        result.add_error(f"File exceeds max job size ({settings.MAX_JOB_SIZE_MB} MB)")

    if file_size == 0:
        result.add_warning("File size is 0 or unknown")

    return result


def validate_password(password: str | None) -> ValidationResult:
    """Validate a password string."""
    result = ValidationResult(valid=True)

    if password is None:
        return result  # no password is valid

    if len(password) == 0:
        result.add_error("Password is empty")

    if len(password) > 256:
        result.add_error("Password too long (max 256 chars)")

    return result


def validate_extraction_size(
    archive_size: int,
    estimated_ratio: float = 3.0,
) -> ValidationResult:
    """
    Estimate extracted size and check against limits.

    Args:
        archive_size: Size of archive in bytes.
        estimated_ratio: Compression ratio estimate (default 3x).
    """
    result = ValidationResult(valid=True)

    estimated = int(archive_size * estimated_ratio)
    max_bytes = settings.MAX_JOB_SIZE_MB * 1024 * 1024

    if estimated > max_bytes:
        result.add_warning(
            f"Estimated extraction size ({estimated // (1024*1024)} MB) "
            f"may exceed limit ({settings.MAX_JOB_SIZE_MB} MB)"
        )

    return result


def validate_multipart_completeness(
    download_dir: Path,
    expected_parts: list[str],
) -> ValidationResult:
    """
    Check that all expected multipart parts exist on disk.

    Args:
        download_dir: Job's downloads directory.
        expected_parts: List of expected filenames.
    """
    result = ValidationResult(valid=True)

    if not expected_parts:
        result.add_error("No parts registered")
        return result

    missing = []
    for part_name in expected_parts:
        part_path = download_dir / part_name
        if not part_path.exists():
            missing.append(part_name)

    if missing:
        result.add_error(f"Missing parts: {', '.join(missing)}")

    return result
