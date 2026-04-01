"""Slack connector — fetches channel history via Slack Bot Token API."""
from __future__ import annotations

import time
from typing import Any

from arms.base_connector import BaseConnector
from storage_layer.chroma_store import ChromaStore, COLLECTION_TELEGRAM
from storage_layer.sqlite_store import SQLiteStore

try:
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
    _SLACK_AVAILABLE = True
except ImportError:
    _SLACK_AVAILABLE = False


class SlackConnector(BaseConnector):
    SOURCE_TYPE = "slack"

    def validate_config(self) -> None:
        if not _SLACK_AVAILABLE:
            raise ValueError("slack_sdk not installed — run: pip install slack-sdk")
        if not self.credentials.get("bot_token"):
            raise ValueError("credentials.bot_token is required (xoxb-...)")
        channels = self.settings.get("channel_ids") or self.settings.get("channel_names")
        if not channels:
            raise ValueError("settings.channel_ids (list) or settings.channel_names (list) required")

    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict[str, Any]:
        self.validate_config()
        client = WebClient(token=self.credentials["bot_token"])
        days_back = int(self.settings.get("days_back", 90))
        oldest = str(time.time() - days_back * 86400)

        channel_ids = self._resolve_channels(client)
        synced = skipped = errors = 0

        for channel_id, channel_name in channel_ids:
            try:
                cursor = None
                while True:
                    kwargs: dict = {
                        "channel": channel_id,
                        "oldest": oldest,
                        "limit": 200,
                    }
                    if cursor:
                        kwargs["cursor"] = cursor

                    resp = client.conversations_history(**kwargs)
                    messages = resp.get("messages", [])

                    for msg in messages:
                        if msg.get("subtype"):  # skip joins, leaves, etc.
                            continue
                        text = msg.get("text", "").strip()
                        if not text:
                            continue

                        msg_id = msg["ts"]
                        source_id = f"slack_{channel_id}_{msg_id}"

                        if sqlite.is_ingested("slack", source_id, project_id):
                            skipped += 1
                            continue

                        user_id = msg.get("user", "unknown")
                        user_name = self._get_user_name(client, user_id)
                        ts_int = int(float(msg_id))

                        chroma.upsert_telegram_message(
                            message_id=hash(source_id) & 0x7FFFFFFF,
                            chat_id=channel_id,
                            chat_name=f"#{channel_name}",
                            sender_name=user_name,
                            sender_id=user_id,
                            text=text,
                            timestamp=ts_int,
                            source="slack",
                        )
                        sqlite.log_ingestion("slack", source_id, project_id=project_id)
                        synced += 1

                    meta = resp.get("response_metadata", {})
                    cursor = meta.get("next_cursor")
                    if not cursor:
                        break

            except SlackApiError as e:
                errors += 1
                continue

        sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok" if not errors else "partial")
        return {"synced": synced, "skipped": skipped, "errors": errors}

    def _resolve_channels(self, client: Any) -> list[tuple[str, str]]:
        """Return list of (channel_id, channel_name) from settings."""
        ids = self.settings.get("channel_ids", [])
        names = self.settings.get("channel_names", [])

        if ids:
            # Resolve names for known IDs
            result = []
            for cid in ids:
                try:
                    info = client.conversations_info(channel=cid)
                    cname = info["channel"]["name"]
                except Exception:
                    cname = cid
                result.append((cid, cname))
            return result

        # Resolve IDs from names
        result = []
        try:
            resp = client.conversations_list(types="public_channel,private_channel", limit=1000)
            chan_map = {c["name"]: c["id"] for c in resp.get("channels", [])}
            for name in names:
                name = name.lstrip("#")
                if name in chan_map:
                    result.append((chan_map[name], name))
        except Exception:
            pass
        return result

    _user_cache: dict[str, str] = {}

    def _get_user_name(self, client: Any, user_id: str) -> str:
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        try:
            info = client.users_info(user=user_id)
            name = info["user"].get("real_name") or info["user"].get("name", user_id)
        except Exception:
            name = user_id
        self._user_cache[user_id] = name
        return name
