"""Fetch Telegram chat history via Telethon (MTProto user API).

Requires TELEGRAM_API_ID and TELEGRAM_API_HASH from https://my.telegram.org.
On first run, Telethon will prompt for your phone number + OTP to authenticate.
The session is saved to storage/telegram_user.session so you only log in once.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


async def fetch_telegram_history(
    api_id: int,
    api_hash: str,
    chat_ids: list[int],
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    session_path: str = "storage/telegram_user.session",
    limit: int = 0,  # 0 = all messages
) -> dict[str, Any]:
    """Fetch all messages from the given chats and ingest into ChromaDB."""
    try:
        from telethon import TelegramClient
        from telethon.tl.types import User, Channel, Chat, MessageMediaPhoto, MessageMediaDocument
    except ImportError:
        raise ImportError("Run: python3 -m pip install telethon")

    Path(session_path).parent.mkdir(parents=True, exist_ok=True)
    # Strip .session extension — Telethon adds it automatically
    session_name = session_path.removesuffix(".session")

    client = TelegramClient(session_name, api_id, api_hash)

    total_ingested = 0
    total_skipped = 0

    async with client:
        await client.start()
        print("  Logged in to Telegram.")

        for chat_id in chat_ids:
            # Read incremental cursor — last message ID synced for this chat
            cursor_key = f"telegram_{chat_id}"
            state = sqlite.get_sync_state(cursor_key)
            min_id = int(state["last_cursor"]) if state.get("last_cursor") else 0

            if min_id:
                print(f"  Fetching new messages from chat {chat_id} (since message id {min_id})...")
            else:
                print(f"  Fetching all messages from chat {chat_id} (first sync)...")

            try:
                entity = await client.get_entity(chat_id)
                chat_name = getattr(entity, "title", None) or getattr(entity, "username", str(chat_id))
            except Exception as e:
                print(f"  Could not resolve chat {chat_id}: {e}")
                continue

            # Build a map of message_id → text for reply context
            msg_map: dict[int, str] = {}
            ingested = 0
            skipped = 0
            max_id_seen = min_id

            # Collect messages newer than min_id
            all_messages = []
            async for msg in client.iter_messages(entity, limit=limit or None, min_id=min_id, reverse=True):
                if not msg.text or not msg.text.strip():
                    skipped += 1
                    continue
                all_messages.append(msg)
                msg_map[msg.id] = msg.text
                if msg.id > max_id_seen:
                    max_id_seen = msg.id

            print(f"    {len(all_messages)} new text messages found, ingesting...")

            for msg in all_messages:
                source_id = f"{chat_id}_{msg.id}"
                if sqlite.is_ingested("telegram", source_id):
                    skipped += 1
                    continue

                text = msg.text

                # Prepend reply context
                if msg.reply_to and msg.reply_to.reply_to_msg_id:
                    parent_text = msg_map.get(msg.reply_to.reply_to_msg_id, "")
                    if parent_text:
                        text = f"[Replying to: {parent_text[:200]}]\n{text}"

                # Sender info
                sender = await msg.get_sender()
                if isinstance(sender, User):
                    sender_name = f"{sender.first_name or ''} {sender.last_name or ''}".strip()
                    sender_id = str(sender.id)
                else:
                    sender_name = getattr(sender, "title", "Unknown") if sender else "Unknown"
                    sender_id = str(getattr(sender, "id", ""))

                # Timestamp
                ts = msg.date
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                timestamp = int(ts.timestamp())

                # Media detection
                has_media = msg.media is not None
                media_type = None
                if isinstance(msg.media, MessageMediaPhoto):
                    media_type = "photo"
                elif isinstance(msg.media, MessageMediaDocument):
                    media_type = "file"

                chroma.upsert_telegram_message(
                    message_id=msg.id,
                    chat_id=str(chat_id),
                    chat_name=chat_name,
                    sender_name=sender_name,
                    sender_id=sender_id,
                    text=text,
                    timestamp=timestamp,
                    source="telegram_api",
                    reply_to_id=msg.reply_to.reply_to_msg_id if msg.reply_to else None,
                    has_media=has_media,
                    media_type=media_type,
                )
                sqlite.log_ingestion("telegram", source_id)
                ingested += 1

            total_ingested += ingested
            total_skipped += skipped
            print(f"    → ingested={ingested}, skipped={skipped}")

            # Save cursor so next sync only fetches newer messages
            if max_id_seen:
                sqlite.set_sync_state(cursor_key, last_cursor=str(max_id_seen))

    sqlite.set_sync_state("telegram_api", metadata={"total_ingested": total_ingested})
    return {"total_ingested": total_ingested, "total_skipped": total_skipped}


def run_fetch(
    api_id: int,
    api_hash: str,
    chat_ids: list[int],
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    session_path: str = "storage/telegram_user.session",
    limit: int = 0,
) -> dict[str, Any]:
    """Synchronous wrapper around the async fetch."""
    return asyncio.run(
        fetch_telegram_history(api_id, api_hash, chat_ids, chroma, sqlite, session_path, limit)
    )
