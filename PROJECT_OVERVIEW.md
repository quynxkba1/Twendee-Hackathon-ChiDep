# Project Brain — System Overview

## What it is

A **multi-source AI knowledge assistant** for a software team. It ingests data from Telegram, Jira, Google Docs, Slack, and Google Drive, stores everything in a vector database, then lets team members ask natural language questions like "What are the current blockers?" or "What did the team decide about the auth system?"

---

## Architecture (2 layers)

```
┌─────────────────────────────────────────────────────────┐
│                    Web UI (Alpine.js)                   │
│              ui/index.html  /  api/static/index.html    │
└────────────────────────┬────────────────────────────────┘
                         │ HTTP
┌────────────────────────▼────────────────────────────────┐
│               FastAPI Backend  (api/main.py)            │
│  /api/projects  /api/sync  /api/chat  /api/data/*       │
└──────────┬──────────────────────────┬───────────────────┘
           │                          │
┌──────────▼──────────┐   ┌──────────▼──────────────────┐
│   PROJECT ARMS      │   │      PROJECT BRAIN          │
│   arms/             │   │      brain/                 │
│ ┌─────────────────┐ │   │ ┌─────────────────────────┐ │
│ │ telegram/       │ │   │ │ agent.py                │ │
│ │  loader.py      │ │   │ │  LiteLLM agentic loop   │ │
│ │  api_loader.py  │ │   │ │  MAX_TOOL_ITERATIONS=5  │ │
│ │ jira/loader.py  │ │   │ │  MAX_TOKENS=1024        │ │
│ │ google_docs/    │ │   │ ├─────────────────────────┤ │
│ │ slack/          │ │   │ │ tools.py (7 tools)      │ │
│ │ google_drive/   │ │   │ │ prompts.py              │ │
│ └─────────────────┘ │   │ └─────────────────────────┘ │
└──────────┬──────────┘   └─────────────────────────────┘
           │ ingest
┌──────────▼──────────────────────────────────────────────┐
│                    STORAGE LAYER                        │
│  storage_layer/chroma_store.py  ←  ChromaDB (vectors)  │
│  storage_layer/sqlite_store.py  ←  SQLite (metadata)   │
│  storage_layer/embeddings.py    ←  all-MiniLM-L6-v2    │
│                                                         │
│  ChromaDB collections:                                  │
│    telegram_messages  |  jira_issues  |  google_docs    │
│    {project_id}__telegram_messages  (project-scoped)   │
└─────────────────────────────────────────────────────────┘
           │ also feeds
┌──────────▼──────────────────────────────────────────────┐
│               Telegram Bot  (bot/)                      │
│  python-telegram-bot v20+, responds when @mentioned     │
└─────────────────────────────────────────────────────────┘
```

---

## Project Structure

```
project-brain/
├── api/
│   ├── main.py                  # All REST endpoints
│   ├── app.py
│   └── static/index.html        # Served frontend (copy of ui/)
├── arms/                        # Data source connectors
│   ├── registry.py              # Source registry + config schema
│   ├── base_connector.py
│   ├── telegram/
│   │   ├── loader.py            # Bot API getUpdates sync
│   │   ├── api_loader.py        # MTProto (Telethon) full history
│   │   ├── historical_loader.py # Telegram Desktop JSON import
│   │   └── realtime_collector.py
│   ├── jira/
│   │   └── loader.py            # JQL paginated sync
│   ├── google_docs/
│   │   └── loader.py            # OAuth2 Docs API + chunking
│   ├── google_drive/
│   │   └── loader.py
│   ├── google_sheets/
│   │   └── loader.py
│   └── slack/
│       └── loader.py
├── brain/                       # AI agent
│   ├── agent.py                 # LiteLLM agentic loop
│   ├── tools.py                 # 7 tool handlers
│   └── prompts.py               # System prompt
├── bot/                         # Telegram bot interface
│   ├── telegram_bot.py
│   ├── handlers.py
│   └── formatter.py
├── config/
│   └── settings.py              # Pydantic settings from .env
├── storage_layer/
│   ├── chroma_store.py          # ChromaDB wrapper
│   ├── sqlite_store.py          # SQLite wrapper
│   └── embeddings.py            # Sentence-transformers loader
├── scripts/                     # CLI ingestion scripts
│   ├── ingest_telegram.py
│   ├── ingest_telegram_api.py
│   ├── ingest_jira.py
│   ├── ingest_google_docs.py
│   └── run_brain_cli.py         # Interactive REPL for testing
├── storage/                     # Runtime data (gitignored)
│   ├── brain.db                 # SQLite database
│   └── chroma/                  # ChromaDB files
├── ui/
│   └── index.html               # Frontend (Alpine.js)
├── main.py                      # Telegram bot entrypoint
├── web_main.py                  # Web UI entrypoint
├── requirements.txt
├── .env.example
└── CLAUDE.md
```

---

## Key Files

| File | Purpose |
|---|---|
| `api/main.py` | All REST endpoints (projects, sync, chat, data display) |
| `ui/index.html` | Frontend with Alpine.js — Projects, Chat, Sync Data tabs |
| `brain/agent.py` | Agentic loop: calls LLM → tools → LLM → final answer |
| `brain/tools.py` | 7 tools: `search_knowledge`, `get_jira_issue`, `list_recent_activity`, `get_document_content`, `get_sprint_summary`, `search_by_person`, `get_project_stats` |
| `brain/prompts.py` | System prompt injected at chat start |
| `arms/telegram/loader.py` | Fetches messages via Bot API `getUpdates` |
| `arms/telegram/api_loader.py` | Fetches full history via MTProto (Telethon) |
| `arms/jira/loader.py` | Syncs issues via Jira REST API v3 `/search/jql` |
| `storage_layer/chroma_store.py` | ChromaDB wrapper — query, insert, get by metadata |
| `storage_layer/sqlite_store.py` | SQLite — `ingestion_log`, `sync_state`, `conversations` |
| `arms/registry.py` | Registry of all supported data sources + their config schema |

---

## Data Flow: Sync

```
User clicks "Sync All"
  → POST /api/projects/{id}/sync
  → arms/telegram/loader.py → getUpdates API → filter by chat_id → ChromaDB + SQLite
  → arms/jira/loader.py     → JQL search paginated → ChromaDB + SQLite
  → returns ingested/skipped counts
  → UI switches to "Sync Data" tab and loads /api/projects/{id}/data/telegram + /jira
```

## Data Flow: Chat

```
User sends message in Chat tab
  → POST /api/projects/{id}/chat
  → brain/agent.py.answer()
  → LiteLLM (Claude/GPT/Gemini) with tool definitions
  → Model calls search_knowledge tool
  → tools.py queries ChromaDB with semantic search (limit=3)
  → Result injected back into conversation
  → Model produces final answer (max 1024 tokens)
```

---

## Storage Details

### ChromaDB (Vector Store)
- **Collections**: `telegram_messages`, `jira_issues`, `google_docs`
- **Project-scoped**: `{project_id}__telegram_messages`, `{project_id}__jira_issues`, etc.
- **Embeddings**: `all-MiniLM-L6-v2` (local, no API cost, 384 dimensions)
- **Metadata filtering**: Unix timestamps for `$gte/$lte` date range queries
- Metadata values must be `str/int/float/bool` — no `None`, lists, or dicts

### SQLite (Metadata Store)
- `ingestion_log` — deduplication by `(source_id, project_id)`
- `sync_state` — `last_cursor` per source for incremental sync
- `conversations` + `conversation_turns` — chat history per project

---

## AI Agent Details

### Tools (7 total)

| Tool | Description |
|---|---|
| `search_knowledge` | Semantic search across all/selected sources |
| `get_jira_issue` | Fetch single issue by key (e.g. `SHIR-42`) |
| `list_recent_activity` | Chronological recent items (default: last 7 days) |
| `get_document_content` | Full Google Doc by ID or title |
| `get_sprint_summary` | All Jira issues in a sprint, grouped by status |
| `search_by_person` | Activity for a specific team member |
| `get_project_stats` | Collection sizes (how many items in each source) |

### Agent Loop (`brain/agent.py`)
1. Build messages: `[system_prompt, ...history, user_message]`
2. Call LLM (LiteLLM)
3. If no tool call on iteration 0 → nudge model to use tools
4. If tool call → execute → append result → repeat
5. If `finish_reason=stop` → return answer
6. Cap at `MAX_TOOL_ITERATIONS=5`

---

## Configuration (`.env`)

```env
# AI Provider (pick one)
AI_PROVIDER=anthropic
BRAIN_MODEL=claude-sonnet-4-6

# Telegram
TELEGRAM_BOT_TOKEN=...
TELEGRAM_MONITORED_CHAT_IDS=-5219269277
TELEGRAM_API_ID=...        # For MTProto/Telethon (full history)
TELEGRAM_API_HASH=...

# Jira
JIRA_URL=https://yourorg.atlassian.net
JIRA_EMAIL=...
JIRA_API_TOKEN=...
JIRA_PROJECT_KEYS=SHIR

# Google Docs
GOOGLE_DOC_IDS=...
```

**Supported AI providers** (switch via `.env`):
```
AI_PROVIDER=anthropic   BRAIN_MODEL=claude-sonnet-4-6
AI_PROVIDER=openai      BRAIN_MODEL=gpt-4o
AI_PROVIDER=gemini      BRAIN_MODEL=gemini/gemini-2.0-flash
AI_PROVIDER=groq        BRAIN_MODEL=groq/qwen/qwen3-32b
```

---

## Running the System

```bash
# Install
python3 -m pip install -r requirements.txt

# Start web UI (http://localhost:8000)
python3 -m uvicorn api.main:app --reload --port 8000

# Start Telegram bot
python3 main.py

# CLI testing (no UI needed)
python3 -m scripts.run_brain_cli
python3 -m scripts.run_brain_cli "What are the blockers?"

# Manual ingestion
python3 -m scripts.ingest_jira --full
python3 -m scripts.ingest_google_docs
```

---

## Current Known Limitations

| # | Issue | Impact |
|---|---|---|
| 1 | `MAX_TOKENS=1024` | Answers get cut off for complex questions |
| 2 | Search `limit=3` results per query | LLM sees very few chunks, misses context |
| 3 | Content truncated at 600 chars/result | Long Jira descriptions / Telegram threads get cut |
| 4 | Single query per question | LLM doesn't always search Telegram + Jira separately |
| 5 | ChromaDB global vs project-scoped collections | CLI writes to global; UI writes to `{project_id}__` prefixed — display endpoints merge both but can miss data |
| 6 | Embedding model `all-MiniLM-L6-v2` | Small/fast but lower quality than `bge-large` or `text-embedding-3-large` |
| 7 | No reranking | Raw vector distance used for relevance, no cross-encoder reranking |
| 8 | History capped at 15,000 chars | Older conversation context dropped silently |

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.10+, FastAPI, uvicorn |
| Frontend | Alpine.js (no build step) |
| Vector DB | ChromaDB (local file storage) |
| Metadata DB | SQLite |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (local) |
| LLM | LiteLLM (Claude, GPT-4o, Gemini, Groq — configurable) |
| Telegram sync | python-telegram-bot + Telethon (MTProto) |
| Jira sync | REST API v3 |
| Google Docs | Google Docs API v1 (OAuth2) |
