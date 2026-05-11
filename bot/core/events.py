"""
Event Bus — lightweight async internal event system.
Supports emit + subscribe with async callbacks.
"""

import asyncio
from collections import defaultdict
from typing import Any, Callable, Coroutine

from utils.logger import get_logger

log = get_logger("events")

# Type alias for event handlers
EventHandler = Callable[..., Coroutine[Any, Any, None]]


class EventBus:
    """
    Simple pub/sub event bus for internal coordination.

    Usage:
        bus = EventBus()
        bus.on("job_created", my_handler)
        await bus.emit("job_created", job_id="abc", user_id=123)
    """

    def __init__(self):
        self._handlers: dict[str, list[EventHandler]] = defaultdict(list)

    def on(self, event: str, handler: EventHandler):
        """Subscribe a handler to an event."""
        self._handlers[event].append(handler)
        log.debug(f"Subscribed {handler.__name__} → {event}")

    def off(self, event: str, handler: EventHandler):
        """Unsubscribe a handler from an event."""
        handlers = self._handlers.get(event, [])
        if handler in handlers:
            handlers.remove(handler)

    async def emit(self, event: str, **kwargs):
        """
        Emit an event, calling all registered handlers.
        Handlers run concurrently. Failures are logged, not propagated.
        """
        handlers = self._handlers.get(event, [])
        if not handlers:
            return

        log.debug(f"Event: {event} → {len(handlers)} handler(s)")

        tasks = []
        for handler in handlers:
            tasks.append(self._safe_call(event, handler, **kwargs))

        await asyncio.gather(*tasks)

    async def _safe_call(self, event: str, handler: EventHandler, **kwargs):
        """Call a handler safely — catch and log any exceptions."""
        try:
            await handler(**kwargs)
        except Exception as e:
            log.error(f"Event handler error [{event}:{handler.__name__}]: {e}")


# ── Event name constants ───────────────────────────────────────

class Events:
    """All event names used in the system."""
    JOB_CREATED = "job_created"
    DOWNLOAD_STARTED = "download_started"
    DOWNLOAD_COMPLETED = "download_completed"
    EXTRACTION_STARTED = "extraction_started"
    EXTRACTION_COMPLETED = "extraction_completed"
    UPLOAD_STARTED = "upload_started"
    UPLOAD_COMPLETED = "upload_completed"
    CLEANUP_STARTED = "cleanup_started"
    JOB_FAILED = "job_failed"
    JOB_CANCELLED = "job_cancelled"
    STATE_CHANGED = "state_changed"


# Singleton bus instance
bus = EventBus()
