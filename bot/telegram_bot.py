"""Build and run the Telegram bot Application."""
from __future__ import annotations

import logging

from telegram.ext import Application, ApplicationBuilder

from arms.telegram.realtime_collector import RealtimeCollector
from bot.handlers import BotHandlers
from brain.agent import ProjectBrain
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)


def build_and_run(
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    brain: ProjectBrain,
) -> None:
    settings = get_settings()

    app: Application = (
        ApplicationBuilder()
        .token(settings.telegram_bot_token)
        .build()
    )

    # Register brain query handlers (group 0 — high priority)
    handlers = BotHandlers(brain=brain, sqlite=sqlite)
    handlers.register(app)

    # Register real-time data collection (group 1 — lower priority)
    collector = RealtimeCollector(
        chroma=chroma,
        sqlite=sqlite,
        monitored_chat_ids=settings.telegram_monitored_chat_ids,
    )
    collector.register(app)

    logger.info("Project Brain bot starting...")
    app.run_polling(drop_pending_updates=True)
