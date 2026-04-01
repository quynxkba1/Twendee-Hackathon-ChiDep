"""Telegram bot message and command handlers."""
from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot.formatter import format_response, split_long_message
from brain.agent import ProjectBrain
from config.settings import get_settings
from storage_layer.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)


class BotHandlers:
    def __init__(self, brain: ProjectBrain, sqlite: SQLiteStore):
        self.brain = brain
        self.sqlite = sqlite
        self.settings = get_settings()

    def register(self, app: Application) -> None:
        """Register all bot handlers on the Application."""
        app.add_handler(CommandHandler("start", self._cmd_start), group=0)
        app.add_handler(CommandHandler("help", self._cmd_help), group=0)
        app.add_handler(CommandHandler("stats", self._cmd_stats), group=0)
        app.add_handler(CommandHandler("clear", self._cmd_clear), group=0)
        app.add_handler(
            MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_message),
            group=0,
        )

    # ── Commands ──────────────────────────────────────────────────────────────

    async def _cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        project = self.settings.project_name
        await update.message.reply_html(
            f"👋 Hi! I'm <b>Project Brain</b> for <b>{project}</b>.\n\n"
            "I have access to your team's Telegram history, Jira issues, and Google Docs. "
            "Ask me anything about the project!\n\n"
            "Examples:\n"
            "• What's the current sprint status?\n"
            "• What did we decide about the authentication approach?\n"
            "• What are the current blockers?\n"
            "• What is @john working on?\n\n"
            "Use /help for more commands."
        )

    async def _cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_html(
            "<b>Project Brain Commands</b>\n\n"
            "/start — Welcome message\n"
            "/stats — Show knowledge base stats\n"
            "/clear — Clear your conversation history\n"
            "/help — This message\n\n"
            "<b>Just ask naturally:</b>\n"
            "• Project status, blockers, risks\n"
            "• Business decisions & rationale\n"
            "• Sprint progress & task details\n"
            "• Team member activities\n"
            "• Document content & specs\n\n"
            "<i>I search Telegram, Jira, and Google Docs to answer.</i>"
        )

    async def _cmd_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        result = self.brain.tool_handler.handle("get_project_stats", {})
        import json
        data = json.loads(result)
        kb = data.get("knowledge_base", {})
        text = (
            "<b>Knowledge Base Stats</b>\n\n"
            f"💬 Telegram messages: <b>{kb.get('telegram_messages', 0)}</b>\n"
            f"📋 Jira issues: <b>{kb.get('jira_issues', 0)}</b>\n"
            f"📄 Google Doc chunks: <b>{kb.get('google_docs_chunks', 0)}</b>"
        )
        await update.message.reply_html(text)

    async def _cmd_clear(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        # Create a fresh conversation by creating new entry
        chat_id = str(update.effective_chat.id)
        user_id = str(update.effective_user.id)
        import sqlite3
        # Delete existing conversation turns by updating last_active to force new conversation
        with self.sqlite._conn() as conn:
            rows = conn.execute(
                "SELECT id FROM conversations WHERE telegram_chat_id=? AND telegram_user_id=? "
                "ORDER BY last_active_at DESC LIMIT 1",
                (chat_id, user_id),
            ).fetchone()
            if rows:
                conn.execute(
                    "DELETE FROM conversation_turns WHERE conversation_id=?",
                    (rows["id"],),
                )
        await update.message.reply_text("✅ Conversation history cleared.")

    # ── Message handler ───────────────────────────────────────────────────────

    async def _handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        msg = update.message
        if not msg or not msg.text:
            return

        chat_id = str(update.effective_chat.id)
        user_id = str(update.effective_user.id) if update.effective_user else "unknown"

        # Only respond in monitored chats (or in DM which has positive chat_id)
        monitored = self.settings.telegram_monitored_chat_ids
        if monitored and int(chat_id) not in monitored and int(chat_id) > 0:
            return

        # In group chats, only respond if bot is mentioned or replied to
        chat_type = msg.chat.type
        if chat_type in ("group", "supergroup"):
            bot_username = context.bot.username
            mentioned = f"@{bot_username}" in (msg.text or "")
            replied_to_bot = (
                msg.reply_to_message
                and msg.reply_to_message.from_user
                and msg.reply_to_message.from_user.id == context.bot.id
            )
            if not mentioned and not replied_to_bot:
                return  # Don't respond to every message in a group

        # Clean the message text (remove bot mention)
        user_text = msg.text
        if context.bot.username:
            user_text = user_text.replace(f"@{context.bot.username}", "").strip()

        if not user_text:
            return

        # Show typing indicator
        await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

        # Get or create conversation
        conv_id = self.sqlite.get_or_create_conversation(chat_id, user_id)

        # Get conversation history
        history = self.sqlite.get_turns(conv_id, limit=self.settings.conversation_history_turns)

        # Save user turn
        self.sqlite.add_turn(conv_id, "user", user_text)

        try:
            # Get answer from brain
            answer = self.brain.answer(user_text, history)
        except Exception as e:
            logger.error(f"Brain error: {e}", exc_info=True)
            answer = "Sorry, I encountered an error while processing your question. Please try again."

        # Save assistant turn
        self.sqlite.add_turn(conv_id, "assistant", answer)

        # Send response (split if too long)
        formatted = format_response(answer)
        chunks = split_long_message(formatted)

        for chunk in chunks:
            await msg.reply_html(chunk, reply_to_message_id=msg.message_id)
