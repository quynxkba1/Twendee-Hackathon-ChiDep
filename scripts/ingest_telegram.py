"""CLI: Load Telegram chat export JSON into the knowledge base.

Usage:
    python -m scripts.ingest_telegram /path/to/result.json
    python -m scripts.ingest_telegram /path/to/export_dir/
"""
from __future__ import annotations

import sys
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from arms.telegram.historical_loader import load_telegram_export
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m scripts.ingest_telegram <path_to_telegram_export>")
        print("  Export path can be a directory or result.json file")
        sys.exit(1)

    export_path = sys.argv[1]
    settings = get_settings()

    print(f"Initializing storage...")
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)

    print(f"Loading Telegram export from: {export_path}")
    result = load_telegram_export(export_path, chroma, sqlite)

    print("\n✅ Telegram ingestion complete!")
    print(f"   Chats processed : {result['chats_processed']}")
    print(f"   Messages ingested: {result['total_ingested']}")
    print(f"   Messages skipped : {result['total_skipped']}")

    stats = chroma.get_collection_stats()
    print(f"\nKnowledge base now has {stats['telegram_messages']} Telegram messages")


if __name__ == "__main__":
    main()
