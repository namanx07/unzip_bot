"""
Extraction Engine — 7z subprocess wrapper.
Uses ProcessManager for lifecycle control.
Supports all major archive formats, passwords, and multipart.
"""

from dataclasses import dataclass
from pathlib import Path

from config.settings import settings
from core.process_manager import ProcessManager
from core.events import bus, Events
from utils.logger import get_logger

log = get_logger("extraction")

# 7z exit code meanings
EXIT_CODES = {
    0: "OK",
    1: "Warning (non-fatal errors)",
    2: "Fatal error",
    7: "Command line error",
    8: "Not enough memory",
    255: "User stopped the process",
}


@dataclass
class ExtractionResult:
    """Structured extraction result."""
    success: bool
    exit_code: int
    message: str
    stdout: str
    stderr: str
    file_count: int = 0
    timed_out: bool = False


class ExtractionEngine:
    """Wraps 7z via ProcessManager. Handles all archive formats uniformly."""

    def __init__(self, process_manager: ProcessManager):
        self.pm = process_manager
        self.sevenz = settings.SEVENZ_PATH

    async def extract(
        self,
        archive_path: Path,
        output_dir: Path,
        job_id: str = "",
        password: str | None = None,
        timeout: int = 600,
    ) -> ExtractionResult:
        """
        Extract an archive to output_dir.

        Args:
            archive_path: Path to archive (or main entry for multipart).
            output_dir: Extraction destination.
            job_id: For process tracking and events.
            password: Optional archive password.
            timeout: Max seconds (default 10 min).
        """
        cmd = self._build_extract_cmd(archive_path, output_dir, password)

        log.info(f"[{job_id}] Extracting: {archive_path.name} → {output_dir}")
        await bus.emit(Events.EXTRACTION_STARTED, job_id=job_id, archive=archive_path.name)

        result = await self.pm.run(
            cmd=cmd,
            process_id=f"extract_{job_id}",
            timeout=timeout,
        )

        # Count extracted files
        file_count = sum(1 for f in output_dir.rglob("*") if f.is_file()) if output_dir.exists() else 0
        status_msg = EXIT_CODES.get(result.exit_code, f"Unknown code: {result.exit_code}")

        extraction_result = ExtractionResult(
            success=result.success,
            exit_code=result.exit_code,
            message=status_msg,
            stdout=result.stdout,
            stderr=result.stderr,
            file_count=file_count,
            timed_out=result.timed_out,
        )

        if result.success:
            log.info(f"[{job_id}] Extracted {file_count} files")
            await bus.emit(
                Events.EXTRACTION_COMPLETED,
                job_id=job_id,
                file_count=file_count,
            )
        else:
            log.error(f"[{job_id}] Extraction failed: {status_msg}")
            if result.stderr:
                log.debug(f"[{job_id}] stderr: {result.stderr[:500]}")

        return extraction_result

    async def test(self, archive_path: Path, password: str | None = None) -> bool:
        """Test archive integrity without extracting."""
        cmd = [self.sevenz, "t", str(archive_path)]
        if password:
            cmd.append(f"-p{password}")

        result = await self.pm.run(cmd=cmd, process_id=f"test_{id(archive_path)}", timeout=120)
        return result.success

    async def list_contents(self, archive_path: Path, password: str | None = None) -> list[str]:
        """List archive contents without extracting."""
        cmd = [self.sevenz, "l", str(archive_path), "-slt"]
        if password:
            cmd.append(f"-p{password}")

        result = await self.pm.run(cmd=cmd, process_id=f"list_{id(archive_path)}", timeout=60)
        if not result.success:
            return []

        files = []
        for line in result.stdout.splitlines():
            if line.startswith("Path = "):
                name = line[7:].strip()
                if name and name != archive_path.name:
                    files.append(name)
        return files

    async def kill_extraction(self, job_id: str) -> bool:
        """Kill a running extraction process."""
        return await self.pm.kill(f"extract_{job_id}")

    def _build_extract_cmd(self, archive: Path, output: Path, password: str | None) -> list[str]:
        """Build the 7z extraction command."""
        cmd = [
            self.sevenz, "x",
            str(archive),
            f"-o{output}",
            "-aoa",              # overwrite all
            "-sccUTF-8",         # UTF-8 console output
            "-bso1", "-bse2",    # stdout/stderr routing
        ]
        if password:
            cmd.append(f"-p{password}")
        else:
            cmd.append("-p-")    # skip password prompt
        return cmd
