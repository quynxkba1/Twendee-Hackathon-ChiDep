# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

On macOS, use `python3` and `python3 -m pip` (the `pip` and `python` aliases may not exist).

```bash
# Install dependencies
python3 -m pip install -r requirements.txt

# Ingest data sources (run before starting the bot)
python3 -m scripts.ingest_telegram /path/to/result.json   # Telegram export
python3 -m scripts.ingest_jira                            # Incremental Jira sync
python3 -m scripts.ingest_jira --full                     # Full Jira re-sync
python3 -m scripts.ingest_google_docs                     # Google Docs sync

# Test the brain without Telegram
python3 -m scripts.run_brain_cli                          # Interactive REPL
python3 -m scripts.run_brain_cli "What are the blockers?" # Single query

# Start the bot
python3 main.py

# Start the multi-project web UI (http://localhost:8000)
python3 -m uvicorn api.main:app --reload --port 8000
```

## Architecture

Two-layer system:

**Project Arms** (`arms/`) — data collectors that ingest into ChromaDB + SQLite:
- `arms/telegram/historical_loader.py` — parses Telegram Desktop JSON exports
- `arms/telegram/realtime_collector.py` — live message listener registered on the bot Application
- `arms/jira/loader.py` — JQL-based sync with incremental support via `sync_state` table
- `arms/google_docs/loader.py` — OAuth2 Docs API with sliding-window chunking

**Project Brain** (`brain/`) — LiteLLM-based multi-provider agent with tool-use loop:
- `brain/agent.py` — agentic loop capped at `MAX_TOOL_ITERATIONS=10`; uses OpenAI-format tool calls where each tool result is appended as its own `role: "tool"` message (not bundled into a single `user` message)
- `brain/tools.py` — 7 tool handlers (search_knowledge, get_jira_issue, list_recent_activity, get_document_content, get_sprint_summary, search_by_person, get_project_stats)
- `brain/prompts.py` — system prompt with dynamic date injection

**Storage** (`storage_layer/`):
- ChromaDB (local) — 3 collections: `telegram_messages`, `jira_issues`, `google_docs`
- SQLite — `ingestion_log`, `sync_state`, `conversations`, `conversation_turns`
- Embeddings use `all-MiniLM-L6-v2` via sentence-transformers (local, no API cost)

**Bot** (`bot/`) — python-telegram-bot v20+ async:
- In groups: only responds when `@mentioned` or replied to
- Uses HTML parse mode (not MarkdownV2) for formatting

## Critical implementation notes

**ChromaDB metadata**: Values must be `str/int/float/bool` — no `None`, no lists, no dicts. `_sanitize_metadata()` in `chroma_store.py` enforces this. Timestamps are stored as Unix int for `$gte/$lte` filtering.

**Agentic loop**: `brain/agent.py` uses LiteLLM's OpenAI-compatible format. Each tool result is appended as a separate `{"role": "tool", "tool_call_id": ..., "content": ...}` message — one per tool call. The `finish_reason` check is `"stop"` or `"tool_calls"`/`"tool_use"` (not Anthropic's `stop_reason`).

**Telegram text field**: Telegram export JSON has a polymorphic `text` field — can be a `str` or a `list[str | dict]`. Always use `_extract_text()` from `historical_loader.py`.

**Bot group behavior**: The bot silently ignores messages in group chats unless `@mentioned` or the message is a direct reply to the bot. DMs always get a response.

**Collection name key**: The ChromaDB collection for Google Docs is named `"google_docs"` (matches `COLLECTION_GDOCS` constant). Use `stats['google_docs']` when accessing `get_collection_stats()` results — not `'google_docs_chunks'` (that label only appears in the `/stats` bot command output).

**Python 3.9 warnings**: Google auth libraries emit `FutureWarning` about Python 3.9 being EOL. These are harmless — everything works. Upgrading to Python 3.10+ would silence them.

## Configuration

Copy `.env.example` to `.env` and fill in all required values. Key fields:
- `TELEGRAM_MONITORED_CHAT_IDS` — comma-separated chat IDs (get from @userinfobot)
- `GOOGLE_DOC_IDS` — doc IDs from the URL `/d/{DOC_ID}/edit`
- First Google Docs run opens a browser for OAuth2; token saved to `storage/token.json`

**AI provider selection** via `AI_PROVIDER` + `BRAIN_MODEL` in `.env`:
```
AI_PROVIDER=anthropic   BRAIN_MODEL=claude-sonnet-4-6
AI_PROVIDER=openai      BRAIN_MODEL=gpt-4o
AI_PROVIDER=gemini      BRAIN_MODEL=gemini/gemini-2.0-flash
AI_PROVIDER=groq        BRAIN_MODEL=groq/qwen/qwen3-32b
```
For Gemini, LiteLLM requires the `gemini/` prefix; `_resolve_model()` in `agent.py` adds it automatically if missing.
