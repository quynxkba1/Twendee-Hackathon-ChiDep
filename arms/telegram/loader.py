"""Telegram connector wrapper for the multi-project API."""
from __future__ import annotations

import requests
from pathlib import Path

from arms.base_connector import BaseConnector
from arms.telegram.historical_loader import load_telegram_export
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

SESSION_PATH = "storage/telegram_user.session"


def _parse_chat_ids(raw: str) -> list[int]:
    return [
        int(c.strip())
        for c in raw.replace(",", "\n").splitlines()
        if c.strip()
    ]


def fetch_via_getUpdates(
    bot_token: str,
    monitored_chat_ids: list[int],
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    project_id: int,
) -> dict:
    """Pull messages from Telegram Bot API getUpdates and ingest into ChromaDB.

    Always starts from offset=0 so no messages are skipped.
    Deduplication is handled by is_ingested() — safe to call repeatedly.
    """
    base_url = f"https://api.telegram.org/bot{bot_token}"
    # Normalise to a set of ints for fast lookup
    monitored_set = {int(c) for c in monitored_chat_ids} if monitored_chat_ids else set()

    ingested = 0
    skipped = 0
    offset = 0  # always start from beginning; is_ingested() handles dedup

    while True:
        params = {
            "offset": offset,
            "limit": 100,
            "allowed_updates": ["message"],
            "timeout": 0,
        }
        resp = requests.get(f"{base_url}/getUpdates", params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("ok"):
            raise RuntimeError(f"Telegram API error: {data.get('description', 'unknown')}")

        updates = data.get("result", [])
        if not updates:
            break

        for update in updates:
            msg = update.get("message") or update.get("channel_post")
            if not msg:
                continue

            # Filter by monitored chat IDs (both sides cast to int)
            chat_id = int(msg["chat"]["id"])
            if monitored_set and chat_id not in monitored_set:
                continue

            text = msg.get("text", "")
            if not text.strip():
                skipped += 1
                continue

            msg_id = msg["message_id"]
            source_id = f"{chat_id}_{msg_id}"
            if sqlite.is_ingested("telegram", source_id):
                skipped += 1
                continue

            sender = msg.get("from") or {}
            sender_name = f"{sender.get('first_name', '')} {sender.get('last_name', '')}".strip() or "Unknown"
            sender_id = str(sender.get("id", ""))
            chat_name = msg["chat"].get("title") or msg["chat"].get("username") or str(chat_id)
            timestamp = msg["date"]

            reply_to_id = None
            if msg.get("reply_to_message"):
                reply_to_id = msg["reply_to_message"]["message_id"]

            chroma.upsert_telegram_message(
                message_id=msg_id,
                chat_id=str(chat_id),
                chat_name=chat_name,
                sender_name=sender_name,
                sender_id=sender_id,
                text=text,
                timestamp=timestamp,
                source="telegram_bot",
                reply_to_id=reply_to_id,
            )
            sqlite.log_ingestion("telegram", source_id)
            ingested += 1

        # Advance past this batch
        offset = updates[-1]["update_id"] + 1

        if len(updates) < 100:
            break

    return {"ingested": ingested, "skipped": skipped}


class TelegramConnector(BaseConnector):
    SOURCE_TYPE = "telegram"

    def validate_config(self) -> None:
        has_bot = bool(self.credentials.get("bot_token"))
        has_chats = bool(self.settings.get("chat_ids"))
        has_export = bool(self.settings.get("export_file"))
        has_api = bool(self.credentials.get("api_id")) and bool(self.credentials.get("api_hash"))
        if not (has_bot or has_chats or has_export or has_api):
            raise ValueError(
                "Provide a Bot Token + Chat IDs for real-time monitoring, "
                "an API ID + API Hash for full history fetch via MTProto, "
                "or an export file path for history import."
            )

    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict:
        self.validate_config()

        # Credentials from source config; fall back to .env settings if not set
        from config.settings import get_settings
        _s = get_settings()

        api_id = (self.credentials.get("api_id") or str(_s.telegram_api_id or "")).strip()
        api_hash = (self.credentials.get("api_hash") or _s.telegram_api_hash or "").strip()
        bot_token = (self.credentials.get("bot_token") or _s.telegram_bot_token or "").strip()

        # Chat IDs: source config → fall back to .env TELEGRAM_MONITORED_CHAT_IDS
        chat_ids_raw = self.settings.get("chat_ids", "").strip()
        if not chat_ids_raw and _s.telegram_monitored_chat_ids:
            chat_ids_raw = ",".join(str(c) for c in _s.telegram_monitored_chat_ids)

        # MTProto full-history fetch via Telethon (preferred when configured)
        if api_id and api_hash and api_id != "0":
            if not chat_ids_raw:
                raise ValueError("Chat IDs are required for MTProto history fetch.")
            chat_ids = _parse_chat_ids(chat_ids_raw)

            base = SESSION_PATH.removesuffix(".session")
            session_file = Path(base + ".session")
            if not session_file.exists():
                raise RuntimeError(
                    "Telegram session not found. Run this once from the terminal to authenticate:\n"
                    "  python3 -m scripts.ingest_telegram_api\n"
                    "After logging in, sync will work automatically from the UI."
                )

            from arms.telegram.api_loader import run_fetch
            result = run_fetch(
                api_id=int(api_id),
                api_hash=api_hash,
                chat_ids=chat_ids,
                chroma=chroma,
                sqlite=sqlite,
                session_path=SESSION_PATH,
                limit=int(self.settings.get("limit", 0)),
            )
            sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
            return {"ingested": result["total_ingested"], "skipped": result["total_skipped"]}

        # Bot token mode — pull via getUpdates
        if bot_token:
            monitored = _parse_chat_ids(chat_ids_raw) if chat_ids_raw else []
            result = fetch_via_getUpdates(bot_token, monitored, chroma, sqlite, project_id)
            sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
            return result

        # Legacy: manual JSON export import
        export_file = self.settings.get("export_file", "").strip()
        if export_file:
            result = load_telegram_export(chroma=chroma, sqlite=sqlite, export_path=export_file)
            sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
            return result

        sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
        return {"ingested": 0, "skipped": 0}
