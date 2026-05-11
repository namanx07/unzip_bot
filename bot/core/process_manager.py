"""
Process Manager — subprocess lifecycle management.
Handles timeouts, process killing, and prevents hanging jobs.
"""

import asyncio
import signal
from dataclasses import dataclass, field
from typing import Optional

from utils.logger import get_logger

log = get_logger("process_manager")


@dataclass
class ProcessResult:
    """Structured result from a managed subprocess."""
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    killed: bool = False

    @property
    def success(self) -> bool:
        return self.exit_code == 0 and not self.timed_out and not self.killed


class ProcessManager:
    """
    Manages subprocesses with timeout enforcement and kill support.
    Prevents extraction jobs from hanging indefinitely.
    """

    def __init__(self):
        self._active: dict[str, asyncio.subprocess.Process] = {}

    async def run(
        self,
        cmd: list[str],
        process_id: str,
        timeout: int = 600,
        cwd: str | None = None,
    ) -> ProcessResult:
        """
        Run a subprocess with lifecycle management.

        Args:
            cmd: Command and arguments.
            process_id: Unique identifier for tracking (e.g. job_id).
            timeout: Max seconds before kill (default 10 min).
            cwd: Working directory for the subprocess.

        Returns:
            ProcessResult with output and status.
        """
        log.info(f"[{process_id}] Starting: {' '.join(cmd[:4])}...")

        try:
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=cwd,
            )
            self._active[process_id] = process

            try:
                stdout_bytes, stderr_bytes = await asyncio.wait_for(
                    process.communicate(),
                    timeout=timeout,
                )

                stdout = stdout_bytes.decode("utf-8", errors="replace")
                stderr = stderr_bytes.decode("utf-8", errors="replace")

                log.info(f"[{process_id}] Exited: code={process.returncode}")

                return ProcessResult(
                    exit_code=process.returncode or 0,
                    stdout=stdout,
                    stderr=stderr,
                )

            except asyncio.TimeoutError:
                log.warning(f"[{process_id}] Timed out after {timeout}s — killing")
                await self._kill_process(process)

                return ProcessResult(
                    exit_code=-1,
                    stdout="",
                    stderr=f"Process timed out after {timeout} seconds",
                    timed_out=True,
                )

        except FileNotFoundError:
            log.error(f"[{process_id}] Binary not found: {cmd[0]}")
            return ProcessResult(
                exit_code=-2,
                stdout="",
                stderr=f"Binary not found: {cmd[0]}",
            )

        except Exception as e:
            log.error(f"[{process_id}] Subprocess error: {e}", exc_info=True)
            return ProcessResult(
                exit_code=-3,
                stdout="",
                stderr=str(e),
            )

        finally:
            self._active.pop(process_id, None)

    async def kill(self, process_id: str) -> bool:
        """Kill a running process by its ID. Returns True if killed."""
        process = self._active.get(process_id)
        if not process:
            return False

        log.warning(f"[{process_id}] Kill requested")
        await self._kill_process(process)
        self._active.pop(process_id, None)
        return True

    async def _kill_process(self, process: asyncio.subprocess.Process):
        """Terminate then kill a process."""
        try:
            process.terminate()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
        except ProcessLookupError:
            pass  # already dead

    @property
    def active_count(self) -> int:
        return len(self._active)

    @property
    def active_ids(self) -> list[str]:
        return list(self._active.keys())
