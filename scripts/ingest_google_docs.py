"""CLI: Sync Google Docs into the knowledge base.

Usage:
    python -m scripts.ingest_google_docs

First run will open a browser for OAuth2 authentication.
Token is saved to storage/token.json for subsequent runs.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from arms.google_docs.loader import sync_google_docs
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def main():
    settings = get_settings()

    if not settings.google_doc_ids:
        print("❌ No Google Doc IDs configured. Set GOOGLE_DOC_IDS in .env")
        sys.exit(1)

    print("Initializing storage...")
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)

    print(f"Syncing {len(settings.google_doc_ids)} Google Doc(s)...")
    result = sync_google_docs(
        chroma=chroma,
        sqlite=sqlite,
        doc_ids=settings.google_doc_ids,
        credentials_file=settings.google_credentials_file,
        token_file=settings.google_token_file,
    )

    if "error" in result:
        print(f"❌ Error: {result['error']}")
        sys.exit(1)

    print(f"\n✅ Google Docs sync complete!")
    print(f"   Documents ingested: {result['ingested']}")

    stats = chroma.get_collection_stats()
    print(f"\nKnowledge base now has {stats['google_docs']} doc chunks")


if __name__ == "__main__":
    main()
