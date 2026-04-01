"""Web UI entry point for Project Brain.

Runs the FastAPI web interface (and optionally the Telegram bot in a background thread).

Usage:
    python3 web_main.py            # Web UI only (http://localhost:8000)
    python3 web_main.py --with-bot # Web UI + Telegram bot
"""
from __future__ import annotations

import argparse
import logging
import sys
import threading
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).parent))

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
    stream=sys.stdout,
)
logger = logging.getLogger(__name__)


def run_telegram_bot():
    """Run Telegram bot in a background thread (blocking)."""
    from brain.agent import ProjectBrain
    from bot.telegram_bot import build_and_run
    from config.settings import get_settings
    from storage_layer.chroma_store import ChromaStore
    from storage_layer.sqlite_store import SQLiteStore

    settings = get_settings()
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)
    brain = ProjectBrain(chroma)
    logger.info("Starting Telegram bot in background thread...")
    build_and_run(chroma=chroma, sqlite=sqlite, brain=brain)


def main():
    parser = argparse.ArgumentParser(description="Project Brain Web UI")
    parser.add_argument("--with-bot", action="store_true", help="Also start Telegram bot")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    args = parser.parse_args()

    if args.with_bot:
        bot_thread = threading.Thread(target=run_telegram_bot, daemon=True)
        bot_thread.start()

    logger.info(f"Starting Project Brain Web UI at http://localhost:{args.port}")
    uvicorn.run("api.app:app", host=args.host, port=args.port, reload=False)


if __name__ == "__main__":
    main()
