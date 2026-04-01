"""CLI: Fetch Telegram chat history via Telethon and ingest into the knowledge base.

Usage:
    python3 -m scripts.ingest_telegram_api            # fetch all messages
    python3 -m scripts.ingest_telegram_api --limit 500  # fetch last 500 messages per chat
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from arms.telegram.api_loader import run_fetch
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def main():
    limit = 0
    if "--limit" in sys.argv:
        idx = sys.argv.index("--limit")
        limit = int(sys.argv[idx + 1])

    settings = get_settings()

    if not settings.telegram_api_id or not settings.telegram_api_hash:
        print("❌ Missing TELEGRAM_API_ID or TELEGRAM_API_HASH in .env")
        print("   Get them from https://my.telegram.org → App configuration")
        sys.exit(1)

    if not settings.telegram_monitored_chat_ids:
        print("❌ TELEGRAM_MONITORED_CHAT_IDS is empty in .env")
        sys.exit(1)

    print("Initializing storage...")
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)

    print(f"Fetching Telegram history for chats: {settings.telegram_monitored_chat_ids}")
    if limit:
        print(f"  (limit: {limit} messages per chat)")

    result = run_fetch(
        api_id=settings.telegram_api_id,
        api_hash=settings.telegram_api_hash,
        chat_ids=settings.telegram_monitored_chat_ids,
        chroma=chroma,
        sqlite=sqlite,
        session_path=settings.telegram_session_path,
        limit=limit,
    )

    print(f"\n✅ Telegram ingestion complete!")
    print(f"   Messages ingested: {result['total_ingested']}")
    print(f"   Messages skipped:  {result['total_skipped']}")

    stats = chroma.get_collection_stats()
    print(f"\nKnowledge base now has {stats['telegram_messages']} Telegram messages")


if __name__ == "__main__":
    main()
