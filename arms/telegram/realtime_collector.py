"""Real-time Telegram message collector.

Registers a MessageHandler on the shared python-telegram-bot Application.
New messages are embedded and stored in ChromaDB.
"""
from __future__ import annotations

from datetime import datetime, timezone

from telegram import Message, Update
from telegram.ext import Application, ContextTypes, MessageHandler, filters

from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


class RealtimeCollector:
    def __init__(
        self,
        chroma: ChromaStore,
        sqlite: SQLiteStore,
        monitored_chat_ids: list[int],
    ):
        self.chroma = chroma
        self.sqlite = sqlite
        self.monitored_chat_ids = set(monitored_chat_ids)

    def register(self, app: Application) -> None:
        """Attach message handler to the bot Application."""
        app.add_handler(
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                self._handle_message,
            ),
            group=1,  # Group 1 = lower priority than brain query handler (group 0)
        )

    async def _handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        msg: Message | None = update.message
        if msg is None:
            return

        chat_id = msg.chat_id
        # Only collect from monitored chats
        if self.monitored_chat_ids and chat_id not in self.monitored_chat_ids:
            return

        msg_id = msg.message_id
        source_id = f"{chat_id}_{msg_id}"

        if self.sqlite.is_ingested("telegram", source_id):
            return

        text = msg.text or ""
        if len(text.strip()) < 5:
            return

        sender = msg.from_user
        sender_name = (
            f"{sender.first_name} {sender.last_name or ''}".strip() if sender else "Unknown"
        )
        sender_id = str(sender.id) if sender else ""

        timestamp = int(msg.date.replace(tzinfo=timezone.utc).timestamp()) if msg.date else int(
            datetime.now(timezone.utc).timestamp()
        )

        reply_to_id = None
        if msg.reply_to_message:
            reply_to_id = msg.reply_to_message.message_id

        self.chroma.upsert_telegram_message(
            message_id=msg_id,
            chat_id=str(chat_id),
            chat_name=msg.chat.title or msg.chat.username or str(chat_id),
            sender_name=sender_name,
            sender_id=sender_id,
            text=text,
            timestamp=timestamp,
            source="telegram_realtime",
            reply_to_id=reply_to_id,
        )
        self.sqlite.log_ingestion("telegram", source_id)
