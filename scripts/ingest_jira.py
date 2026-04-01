"""CLI: Sync Jira issues into the knowledge base.

Usage:
    python -m scripts.ingest_jira              # Incremental sync
    python -m scripts.ingest_jira --full       # Full re-sync
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from arms.jira.loader import sync_jira
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def main():
    full_sync = "--full" in sys.argv
    settings = get_settings()

    if not settings.jira_server_url:
        print("❌ Jira not configured. Set JIRA_SERVER_URL, JIRA_USERNAME, JIRA_API_TOKEN in .env")
        sys.exit(1)

    print(f"Initializing storage...")
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)

    mode = "full" if full_sync else "incremental"
    print(f"Starting {mode} Jira sync for projects: {settings.jira_project_keys}")

    result = sync_jira(
        chroma=chroma,
        sqlite=sqlite,
        server_url=settings.jira_server_url,
        username=settings.jira_username,
        api_token=settings.jira_api_token,
        project_keys=settings.jira_project_keys,
        incremental=not full_sync,
    )

    print(f"\n✅ Jira sync complete!")
    print(f"   Issues ingested: {result['ingested']}")

    stats = chroma.get_collection_stats()
    print(f"\nKnowledge base now has {stats['jira_issues']} Jira issues")


if __name__ == "__main__":
    main()
