"""Load Telegram chat export JSON files into ChromaDB.

Telegram Desktop export path: Settings > Advanced > Export Telegram Data
Export as JSON. The file is named result.json and contains one or more chats.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def _extract_text(text_field: Any) -> str:
    """Handle Telegram's polymorphic text field (str or list of str/dict)."""
    if isinstance(text_field, str):
        return text_field
    if isinstance(text_field, list):
        parts = []
        for item in text_field:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(item.get("text", ""))
        return "".join(parts)
    return ""


def _parse_timestamp(date_str: str) -> int:
    """Convert Telegram's ISO datetime string to unix timestamp."""
    try:
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except Exception:
        return 0


def _load_chat(
    chat: dict,
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    min_text_len: int = 5,
) -> tuple[int, int]:
    """Ingest a single chat object. Returns (ingested, skipped) counts."""
    messages: list[dict] = chat.get("messages", [])
    chat_id = str(chat.get("id", "unknown"))
    chat_name = chat.get("name", "Unknown Chat")

    ingested = 0
    skipped = 0

    # Build reply map for context threading
    msg_map: dict[int, dict] = {m["id"]: m for m in messages if "id" in m}

    for msg in messages:
        if msg.get("type") != "message":
            skipped += 1
            continue

        msg_id = msg.get("id")
        if msg_id is None:
            skipped += 1
            continue

        source_id = f"{chat_id}_{msg_id}"
        if sqlite.is_ingested("telegram", source_id):
            skipped += 1
            continue

        text = _extract_text(msg.get("text", ""))
        if len(text.strip()) < min_text_len:
            skipped += 1
            continue

        # Optionally prepend reply context for richer embeddings
        reply_to_id = msg.get("reply_to_message_id")
        if reply_to_id and reply_to_id in msg_map:
            parent_text = _extract_text(msg_map[reply_to_id].get("text", ""))
            if parent_text.strip():
                text = f"[Replying to: {parent_text[:200]}]\n{text}"

        timestamp = _parse_timestamp(msg.get("date", ""))
        sender_name = msg.get("from", "Unknown")
        sender_id = str(msg.get("from_id", ""))

        media_type = None
        has_media = False
        if msg.get("photo"):
            has_media, media_type = True, "photo"
        elif msg.get("file"):
            has_media, media_type = True, "file"
        elif msg.get("voice"):
            has_media, media_type = True, "voice"

        chroma.upsert_telegram_message(
            message_id=msg_id,
            chat_id=chat_id,
            chat_name=chat_name,
            sender_name=sender_name,
            sender_id=sender_id,
            text=text,
            timestamp=timestamp,
            source="telegram_historical",
            reply_to_id=reply_to_id,
            has_media=has_media,
            media_type=media_type,
        )
        sqlite.log_ingestion("telegram", source_id)
        ingested += 1

    return ingested, skipped


def load_telegram_export(
    export_path: str,
    chroma: ChromaStore,
    sqlite: SQLiteStore,
) -> dict[str, Any]:
    """
    Main entry point. Accepts either:
    - A path to result.json (Telegram export root)
    - A path to a directory containing result.json

    Returns summary stats.
    """
    path = Path(export_path)
    if path.is_dir():
        path = path / "result.json"

    if not path.exists():
        raise FileNotFoundError(f"Telegram export not found: {path}")

    print(f"Loading Telegram export from {path}...")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    total_ingested = 0
    total_skipped = 0
    chats_processed = 0

    # Export can be a single chat or a root object with multiple chats
    if "chats" in data:
        chats = data["chats"].get("list", [])
    elif "messages" in data:
        chats = [data]  # Single chat export
    else:
        chats = []

    for chat in chats:
        chat_name = chat.get("name", "unknown")
        print(f"  Processing chat: {chat_name} ({len(chat.get('messages', []))} messages)")
        ingested, skipped = _load_chat(chat, chroma, sqlite)
        print(f"    → ingested={ingested}, skipped={skipped}")
        total_ingested += ingested
        total_skipped += skipped
        chats_processed += 1

    sqlite.set_sync_state(
        "telegram_historical",
        metadata={"chats_processed": chats_processed, "total_ingested": total_ingested},
    )

    return {
        "chats_processed": chats_processed,
        "total_ingested": total_ingested,
        "total_skipped": total_skipped,
    }
