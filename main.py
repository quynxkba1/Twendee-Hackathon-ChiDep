"""Project Brain — main entrypoint.

Starts the Telegram bot with:
- Real-time message collection (Project Arms)
- AI-powered Q&A (Project Brain)

Usage:
    python main.py
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

# Ensure project root is on path when running directly
sys.path.insert(0, str(Path(__file__).parent))

from bot.telegram_bot import build_and_run
from brain.agent import ProjectBrain
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def main():
    settings = get_settings()
    logger.info(f"Starting Project Brain for: {settings.project_name}")

    # Initialize storage
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)

    # Log current knowledge base size
    stats = chroma.get_collection_stats()
    logger.info(
        f"Knowledge base: {stats['telegram_messages']} messages, "
        f"{stats['jira_issues']} Jira issues, "
        f"{stats['google_docs']} doc chunks"
    )

    # Initialize brain
    brain = ProjectBrain(chroma)

    # Start Telegram bot (blocking)
    build_and_run(chroma=chroma, sqlite=sqlite, brain=brain)


if __name__ == "__main__":
    main()
