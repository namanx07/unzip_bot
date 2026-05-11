"""
Handler registry — auto-discovers and registers all handler modules.

Each handler module must expose a `register(app, **services)` function.
"""

from bot.handlers import start, extract, status, admin

# Ordered list — registration order matters in Pyrogram
# (first registered handler that matches wins)
ALL_HANDLERS = [
    start,
    extract,
    status,
    admin,
]


def register_all(app, **services):
    """
    Register all handler modules with the Pyrogram app.

    Args:
        app: Pyrogram Client instance.
        **services: Keyword args passed to each handler's register().
                    Expected keys: job_manager, cleanup_worker
    """
    for module in ALL_HANDLERS:
        module.register(app, **services)
