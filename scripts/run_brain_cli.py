"""CLI: Query the Project Brain directly without Telegram (for testing).

Usage:
    python -m scripts.run_brain_cli
    python -m scripts.run_brain_cli "What are the current blockers?"
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from brain.agent import ProjectBrain
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def main():
    settings = get_settings()
    chroma = ChromaStore(settings.chroma_persist_dir)
    sqlite = SQLiteStore(settings.sqlite_db_path)
    brain = ProjectBrain(chroma)

    stats = chroma.get_collection_stats()
    print(f"Project Brain ready | {settings.project_name}")
    print(f"Knowledge: {stats['telegram_messages']} messages, {stats['jira_issues']} issues, {stats['google_docs']} doc chunks")
    print("Type 'exit' or Ctrl+C to quit.\n")

    # Single query mode
    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
        print(f"Q: {query}")
        answer = brain.answer(query)
        print(f"\nA: {answer}")
        return

    # Interactive REPL
    history = []
    while True:
        try:
            query = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye!")
            break

        if not query:
            continue
        if query.lower() in ("exit", "quit", "q"):
            break

        answer = brain.answer(query, history)
        print(f"\nBrain: {answer}\n")

        history.append({"role": "user", "content": query})
        history.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
