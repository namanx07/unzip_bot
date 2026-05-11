"""
Structured Errors — centralized error types for the extraction pipeline.
No raw exceptions leaked to the user.
"""


class ExtractBotError(Exception):
    """Base error for all extractbot operations."""

    def __init__(self, message: str, job_id: str = "", recoverable: bool = False):
        self.message = message
        self.job_id = job_id
        self.recoverable = recoverable
        super().__init__(message)

    def __str__(self):
        prefix = f"[{self.job_id}] " if self.job_id else ""
        return f"{prefix}{self.message}"


class DownloadError(ExtractBotError):
    """File download failed."""
    pass


class ExtractionError(ExtractBotError):
    """Archive extraction failed."""
    pass


class ExtractionTimeoutError(ExtractionError):
    """Extraction exceeded time limit."""

    def __init__(self, job_id: str = "", timeout: int = 0):
        super().__init__(
            message=f"Extraction timed out after {timeout}s",
            job_id=job_id,
            recoverable=False,
        )
        self.timeout = timeout


class UploadError(ExtractBotError):
    """File upload failed."""

    def __init__(self, message: str, job_id: str = "", failed_files: list[str] | None = None):
        super().__init__(message=message, job_id=job_id, recoverable=True)
        self.failed_files = failed_files or []


class CorruptArchiveError(ExtractionError):
    """Archive is corrupted or unreadable."""

    def __init__(self, job_id: str = "", archive_name: str = ""):
        super().__init__(
            message=f"Corrupt archive: {archive_name}",
            job_id=job_id,
            recoverable=False,
        )


class InvalidPasswordError(ExtractionError):
    """Wrong or missing password for protected archive."""

    def __init__(self, job_id: str = ""):
        super().__init__(
            message="Wrong password or password required",
            job_id=job_id,
            recoverable=True,
        )


class MultipartIncompleteError(ExtractBotError):
    """Missing parts in a multipart archive."""

    def __init__(self, job_id: str = "", missing: list[str] | None = None):
        self.missing = missing or []
        super().__init__(
            message=f"Missing multipart parts: {', '.join(self.missing)}",
            job_id=job_id,
            recoverable=True,
        )


class DiskSpaceError(ExtractBotError):
    """Insufficient disk space."""

    def __init__(self, free_mb: float = 0, required_mb: float = 0):
        super().__init__(
            message=f"Disk space low: {free_mb:.0f} MB free, need {required_mb:.0f} MB",
            recoverable=False,
        )


def classify_7z_error(exit_code: int, stderr: str, job_id: str = "") -> ExtractionError:
    """Classify a 7z exit code into the appropriate structured error."""
    stderr_lower = stderr.lower()

    if "wrong password" in stderr_lower or "password" in stderr_lower:
        return InvalidPasswordError(job_id=job_id)

    if "cannot open" in stderr_lower or "is not archive" in stderr_lower:
        return CorruptArchiveError(job_id=job_id)

    if exit_code == 8:
        return ExtractionError("Not enough memory for extraction", job_id=job_id)

    return ExtractionError(
        message=f"Extraction failed (exit code {exit_code})",
        job_id=job_id,
    )
