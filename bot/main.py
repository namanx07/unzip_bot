"""
ExtractBot — Main Entrypoint

Startup sequence:
1. Load config
2. Initialize logging
3. Initialize storage
4. Initialize core services (JobManager, ProcessManager)
5. Initialize workers (Queue, Retry, Cleanup)
6. Register event hooks
7. Initialize bot layer (ExtractBot)
8. Wire Pyrogram client into core
9. Start all workers
10. Start bot
11. Wait for shutdown signal
12. Graceful shutdown (reverse order)
"""

import asyncio
import signal
import sys

from utils.logger import setup_logger

log = setup_logger()


# ── Startup ────────────────────────────────────────────────────

async def startup():
    """Initialize all systems and return component references."""
    log.info("=" * 55)
    log.info("  ExtractBot — Remote Extraction Infrastructure")
    log.info("=" * 55)

    # ── 1. Config (auto-loaded via import) ─────────────────
    from config.settings import settings
    log.info(f"Config loaded: data={settings.DATA_DIR}, logs={settings.LOG_DIR}")
    log.info(f"Authorized users: {settings.AUTHORIZED_USERS or 'ALL (dev mode)'}")

    # ── 2. Storage ─────────────────────────────────────────
    from storage.manager import StorageManager
    storage = StorageManager()

    # ── 3. Core services ───────────────────────────────────
    from core.job_manager import JobManager

    job_manager = JobManager(client=None, storage=storage)
    log.info("Core services initialized")

    # ── 4. Workers ─────────────────────────────────────────
    from storage.cleanup import CleanupWorker
    from core.queue_worker import QueueWorker
    from core.retry_worker import RetryWorker

    cleanup_worker = CleanupWorker(
        storage_manager=storage,
        active_jobs=job_manager.active_jobs,
    )

    queue_worker = QueueWorker(job_manager=job_manager)
    retry_worker = RetryWorker(job_manager=job_manager, storage_manager=storage)

    log.info("Workers initialized")

    # ── 5. Event hooks ─────────────────────────────────────
    from core.event_hooks import register_all_hooks
    register_all_hooks()

    # ── 6. Bot layer ───────────────────────────────────────
    from bot.client import ExtractBot

    bot = ExtractBot(
        job_manager=job_manager,
        cleanup_worker=cleanup_worker,
    )

    # ── 7. Wire Pyrogram client into core ──────────────────
    job_manager._wire_client(bot.app)
    log.info("Pyrogram client wired into core services")

    return {
        "bot": bot,
        "job_manager": job_manager,
        "storage": storage,
        "cleanup_worker": cleanup_worker,
        "queue_worker": queue_worker,
        "retry_worker": retry_worker,
    }


# ── Shutdown ───────────────────────────────────────────────────

async def shutdown(components: dict):
    """Graceful shutdown — stop workers then bot (reverse startup order)."""
    log.info("Shutting down…")

    # Stop workers first
    for name in ["retry_worker", "queue_worker", "cleanup_worker"]:
        worker = components.get(name)
        if worker:
            try:
                await worker.stop()
                log.info(f"  ✓ {name} stopped")
            except Exception as e:
                log.error(f"  ✗ {name} stop failed: {e}")

    # Stop bot last
    bot = components.get("bot")
    if bot:
        try:
            await bot.stop()
            log.info("  ✓ Bot stopped")
        except Exception as e:
            log.error(f"  ✗ Bot stop failed: {e}")

    log.info("=" * 55)
    log.info("  Shutdown complete")
    log.info("=" * 55)


# ── Main Loop ──────────────────────────────────────────────────

async def main():
    """Main async entrypoint."""
    components = {}
    stop_event = asyncio.Event()

    # Handle SIGINT / SIGTERM gracefully
    def _signal_handler():
        log.info("Signal received — initiating shutdown")
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            # Windows doesn't support add_signal_handler
            pass

    try:
        # Startup
        components = await startup()

        # Start bot
        await components["bot"].start()

        # Start background workers
        components["cleanup_worker"].start()
        components["queue_worker"].start()
        components["retry_worker"].start()

        log.info("")
        log.info("  ✅ All systems online")
        log.info("  Press Ctrl+C to stop")
        log.info("")

        # Wait for shutdown signal
        await stop_event.wait()

    except KeyboardInterrupt:
        pass
    except Exception as e:
        log.error(f"Fatal startup error: {e}", exc_info=True)
    finally:
        await shutdown(components)


# ── Entrypoint ─────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
