"""
Queue Worker — processes extraction jobs sequentially.
Decouples job submission from execution.
"""

import asyncio
from dataclasses import dataclass
from typing import Any

from core.events import bus, Events
from utils.logger import get_logger

log = get_logger("queue_worker")


@dataclass
class QueueItem:
    """A job waiting to be processed."""
    job_id: str
    user_id: int
    chat_id: int
    message: Any  # pyrogram.types.Message
    password: str | None = None


class QueueWorker:
    """
    Async job queue — receives jobs from the bot layer,
    processes them sequentially through the pipeline.
    """

    def __init__(self, job_manager):
        self.job_manager = job_manager
        self._queue: asyncio.Queue[QueueItem] = asyncio.Queue()
        self._task: asyncio.Task | None = None
        self._running = False

    def start(self):
        """Start the queue consumer loop."""
        self._running = True
        self._task = asyncio.create_task(self._consumer_loop())
        log.info("Queue worker started")

    async def stop(self):
        """Gracefully stop — finish current job, drain remaining."""
        self._running = False
        if self._task:
            # Put a sentinel to unblock the queue
            await self._queue.put(None)
            try:
                await asyncio.wait_for(self._task, timeout=30)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
        log.info(f"Queue worker stopped (remaining: {self._queue.qsize()})")

    async def submit(self, item: QueueItem):
        """Submit a job to the queue."""
        await self._queue.put(item)
        log.info(f"Queued job {item.job_id} (queue size: {self._queue.qsize()})")

    @property
    def pending_count(self) -> int:
        return self._queue.qsize()

    async def _consumer_loop(self):
        """Main consumer — processes items one at a time."""
        while self._running:
            try:
                item = await self._queue.get()

                # Sentinel check for shutdown
                if item is None:
                    break

                await self._process_item(item)
                self._queue.task_done()

            except asyncio.CancelledError:
                break
            except Exception as e:
                log.error(f"Queue consumer error: {e}", exc_info=True)

    async def _process_item(self, item: QueueItem):
        """Process a single queue item through the pipeline."""
        log.info(f"Processing job {item.job_id} from queue")

        try:
            await self.job_manager.execute_pipeline(
                job_id=item.job_id,
                message=item.message,
                chat_id=item.chat_id,
            )
        except Exception as e:
            log.error(f"Pipeline failed for job {item.job_id}: {e}")
            await bus.emit(
                Events.JOB_FAILED,
                job_id=item.job_id,
                error=str(e),
            )
