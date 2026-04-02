# Tài Liệu Kỹ Thuật — Project Brain

> **Phiên bản:** 1.0
> **Ngày cập nhật:** 02/04/2026
> **Nhóm phát triển:** Twendee Software

---

## Mục Lục

1. [Tổng Quan Hệ Thống](#1-tổng-quan-hệ-thống)
2. [Yêu Cầu Hệ Thống](#2-yêu-cầu-hệ-thống)
3. [Kiến Trúc Tổng Thể](#3-kiến-trúc-tổng-thể)
4. [Các Thành Phần Chính](#4-các-thành-phần-chính)
5. [Luồng Dữ Liệu](#5-luồng-dữ-liệu)
6. [Cơ Sở Dữ Liệu](#6-cơ-sở-dữ-liệu)
7. [API Reference](#7-api-reference)
8. [Cài Đặt & Triển Khai](#8-cài-đặt--triển-khai)
9. [Cấu Hình Hệ Thống](#9-cấu-hình-hệ-thống)
10. [Bảo Mật](#10-bảo-mật)
11. [Khả Năng Mở Rộng](#11-khả-năng-mở-rộng)

---

## 1. Tổng Quan Hệ Thống

### 1.1 Mô Tả

**Project Brain** là hệ thống trợ lý AI đa nguồn dữ liệu dành cho các nhóm phát triển phần mềm. Hệ thống thu thập dữ liệu từ nhiều nền tảng (Jira, Telegram, Google Docs, Slack, Google Sheets, Google Drive), lưu trữ vào cơ sở dữ liệu vector, và cho phép thành viên đặt câu hỏi bằng ngôn ngữ tự nhiên để nhận câu trả lời dựa trực tiếp trên dữ liệu thực của dự án.

### 1.2 Tính Năng Cốt Lõi

| Tính năng | Mô tả |
|-----------|-------|
| **Thu thập dữ liệu đa nguồn** | Tự động đồng bộ từ Jira, Telegram, Google Docs, Slack, Google Sheets, Google Drive |
| **Hỏi đáp AI** | Trả lời câu hỏi bằng ngôn ngữ tự nhiên (tiếng Việt & tiếng Anh) dựa trên dữ liệu thực |
| **Báo cáo tự động** | Tạo báo cáo tổng quan dự án: tiến độ, milestone, rủi ro, quyết định |
| **Đa dự án** | Quản lý nhiều dự án song song, dữ liệu cô lập theo từng dự án |
| **Đa nhà cung cấp AI** | Hỗ trợ Claude, GPT-4, Gemini, Groq |
| **Giao diện Web & Bot** | Web UI hiện đại + Telegram Bot |

### 1.3 Stack Công Nghệ

| Tầng | Công nghệ |
|------|-----------|
| **Backend** | Python 3.10+, FastAPI, Uvicorn |
| **Frontend** | Alpine.js, HTML5, CSS3 (không cần build step) |
| **Vector Database** | ChromaDB (local persistent) |
| **Metadata Database** | SQLite 3 |
| **Embeddings** | `sentence-transformers/all-MiniLM-L6-v2` (384 chiều, chạy local) |
| **LLM** | LiteLLM (abstraction layer) → Anthropic / OpenAI / Google / Groq |
| **Telegram** | `python-telegram-bot` v20+ (Bot API) + `telethon` (MTProto) |
| **Jira** | `jira-python` REST API v3 |
| **Google APIs** | `google-api-python-client` (OAuth2) |
| **Slack** | `slack-sdk` |
| **HTTP** | `aiohttp`, `requests` |
| **Config** | `pydantic-settings`, `python-dotenv` |

---

## 2. Yêu Cầu Hệ Thống

### 2.1 Phần Cứng Tối Thiểu

| Tài nguyên | Tối thiểu | Khuyến nghị |
|------------|-----------|-------------|
| CPU | 2 cores | 4+ cores |
| RAM | 4 GB | 8 GB |
| Ổ đĩa | 2 GB trống | 10 GB (dữ liệu lớn) |
| Kết nối mạng | Bắt buộc | Băng thông ổn định |

> **Lưu ý:** Model embedding `all-MiniLM-L6-v2` (~90 MB) được tải về lần đầu và cache lại. Cần kết nối internet lần đầu chạy.

### 2.2 Phần Mềm

- **Python** 3.10 trở lên (`python3 --version`)
- **pip** hoặc `python3 -m pip`
- **Git** (để clone/cập nhật code)

### 2.3 Tài Khoản & API Keys Cần Thiết

| Dịch vụ | Bắt buộc | Mục đích |
|---------|---------|---------|
| Anthropic / OpenAI / Gemini / Groq | **Có** (ít nhất 1) | Chạy LLM |
| Telegram Bot Token | Tùy chọn | Giao diện Telegram Bot |
| Jira API Token | Tùy chọn | Đồng bộ issues |
| Google OAuth2 Credentials | Tùy chọn | Đồng bộ Docs, Sheets, Drive |
| Slack Bot Token | Tùy chọn | Đồng bộ kênh Slack |

---

## 3. Kiến Trúc Tổng Thể

### 3.1 Sơ Đồ Kiến Trúc

```
┌─────────────────────────────────────────────────────────────┐
│                    GIAO DIỆN NGƯỜI DÙNG                     │
│                                                             │
│   ┌──────────────────────────┐   ┌─────────────────────┐   │
│   │   Web UI (Alpine.js)     │   │   Telegram Bot      │   │
│   │   ui/index.html          │   │   bot/              │   │
│   │   http://localhost:8000  │   │   (python-tg-bot)   │   │
│   └────────────┬─────────────┘   └──────────┬──────────┘   │
└────────────────│────────────────────────────│──────────────┘
                 │ HTTP/REST                  │ Bot API
┌────────────────▼────────────────────────────▼──────────────┐
│                   BACKEND API (FastAPI)                     │
│                     api/main.py                             │
│                                                             │
│  /api/projects     /api/query     /api/overview             │
│  /api/sources      /api/sync      /api/history              │
└────────────┬────────────────────────────────┬──────────────┘
             │                                │
┌────────────▼──────────────┐   ┌────────────▼──────────────┐
│    PROJECT ARMS            │   │    PROJECT BRAIN           │
│    (Thu thập dữ liệu)      │   │    (Trả lời AI)           │
│    arms/                   │   │    brain/                  │
│                            │   │                            │
│  ┌──────────────────────┐  │   │  ┌──────────────────────┐ │
│  │ Telegram connector   │  │   │  │  agent.py            │ │
│  │ Jira connector       │  │   │  │  (Agentic loop)      │ │
│  │ Google Docs connector│  │   │  ├──────────────────────┤ │
│  │ Google Sheets        │  │   │  │  tools.py            │ │
│  │ Google Drive         │  │   │  │  (7 tool handlers)   │ │
│  │ Slack connector      │  │   │  ├──────────────────────┤ │
│  └──────────┬───────────┘  │   │  │  prompts.py          │ │
└─────────────│──────────────┘   │  │  query_expander.py   │ │
              │ ingest           │  │  reranker.py         │ │
              │                  │  └──────────────────────┘ │
┌─────────────▼──────────────────▼──────────────────────────┐
│                     STORAGE LAYER                          │
│                                                            │
│  ┌────────────────────────┐   ┌──────────────────────────┐ │
│  │  ChromaDB              │   │  SQLite                  │ │
│  │  storage/chroma/       │   │  storage/brain.db        │ │
│  │                        │   │                          │ │
│  │  • telegram_messages   │   │  • projects              │ │
│  │  • jira_issues         │   │  • source_config         │ │
│  │  • google_docs         │   │  • conversations         │ │
│  │  • unified_knowledge   │   │  • conversation_turns    │ │
│  │  (project-scoped)      │   │  • ingestion_log         │ │
│  └────────────────────────┘   │  • sync_state            │ │
│                                │  • project_overviews    │ │
│  Embeddings: all-MiniLM-L6-v2  └──────────────────────────┘ │
└────────────────────────────────────────────────────────────┘
```

### 3.2 Nguyên Tắc Thiết Kế

1. **Dữ liệu là sự thật** — AI chỉ được phép trả lời dựa trên dữ liệu từ tool, không được bịa đặt
2. **Cô lập dự án** — Mỗi dự án có tập ChromaDB collection riêng (`{project_id}__collection_name`)
3. **Zero hallucination** — System prompt yêu cầu LLM gọi tool trước, không trả lời từ bộ nhớ
4. **Local-first** — Embeddings chạy hoàn toàn local, không tốn API call
5. **Đa nhà cung cấp** — LiteLLM trừu tượng hóa tất cả LLM providers

---

## 4. Các Thành Phần Chính

### 4.1 Project Arms (arms/)

Tầng thu thập dữ liệu — các connector độc lập cho từng nguồn.

#### Cấu trúc

```
arms/
├── base_connector.py      # Abstract base class (interface chung)
├── registry.py            # Đăng ký connectors, schema cấu hình
├── synthesizer.py         # Tổng hợp unified knowledge
├── google_auth.py         # Tiện ích OAuth2 dùng chung
├── jira/loader.py         # Jira REST API v3
├── telegram/
│   ├── loader.py          # Telegram Bot API (getUpdates)
│   ├── api_loader.py      # Telethon MTProto (lịch sử đầy đủ)
│   ├── historical_loader.py # Import JSON export từ Telegram Desktop
│   └── realtime_collector.py # Listener tin nhắn thời gian thực
├── google_docs/loader.py  # Google Docs API với chunking
├── google_sheets/loader.py # Google Sheets rows
├── google_drive/loader.py  # Duyệt folder đệ quy
└── slack/loader.py         # Slack Web API
```

#### Interface Connector

```python
class BaseConnector:
    SOURCE_TYPE: str  # "jira", "telegram", "google_docs", ...

    def validate_config(self) -> None:
        """Kiểm tra credentials & settings đầy đủ."""
        raise NotImplementedError

    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict:
        """Đồng bộ dữ liệu → ChromaDB. Trả về {ingested, skipped}."""
        raise NotImplementedError
```

#### Jira Connector (`arms/jira/loader.py`)

- **Giao thức:** Jira REST API v3 (`/rest/api/3/search/jql`)
- **Pagination:** NextPageToken-based (100 issues/page)
- **Đồng bộ tăng dần:** Lưu `last_sync_at` vào `sync_state`, chỉ fetch issues được cập nhật sau thời điểm đó
- **Dữ liệu trích xuất:**
  - Summary, description (ADF format → plain text)
  - Status, priority, assignee, reporter
  - Sprint (customfield_10020), due date, story points
  - Epic (next-gen: parent; classic: customfield_10014)
  - Comments (tối đa 10 comment đầu)
  - Resolution

#### Telegram Connectors

| Connector | Giao thức | Phạm vi |
|-----------|-----------|---------|
| `loader.py` | Bot API (`getUpdates`) | Chỉ tin nhắn sau khi bot được thêm |
| `api_loader.py` | MTProto (Telethon) | Toàn bộ lịch sử kênh |
| `historical_loader.py` | JSON file (Telegram Desktop export) | Import offline |
| `realtime_collector.py` | Bot API handlers | Lắng nghe thời gian thực |

#### Google Docs Connector (`arms/google_docs/loader.py`)

- **Xác thực:** OAuth2 với auto-refresh token
- **Chunking:** Chia tài liệu thành chunks ~500 ký tự, có overlap
- **Lưu trữ:** Mỗi chunk là 1 document trong ChromaDB với metadata `chunk_index`, `total_chunks`
- **Cập nhật:** Xóa chunks cũ trước khi upsert khi sync lại

---

### 4.2 Project Brain (brain/)

Tầng xử lý AI — vòng lặp agentic và tool execution.

#### Agent (`brain/agent.py`)

**Vòng lặp agentic (tối đa `MAX_TOOL_ITERATIONS = 8` vòng):**

```
1. Build messages: [system_prompt, ...history, user_question]
2. Gọi litellm.completion(model, messages, tools, tool_choice="auto")
3. Kiểm tra response:
   ├── Iteration 0, không có tool call → nudge: "Hãy search trước"
   ├── finish_reason = "stop" → Trả về câu trả lời
   └── Có tool_calls:
       a. Append assistant message với tool_calls
       b. Với mỗi tool call:
          - Parse JSON arguments
          - Gọi ToolHandler.handle(name, args)
          - Append tool result: {role:"tool", tool_call_id:..., content:...}
       c. Quay lại bước 2
4. Hết vòng lặp → Trả về thông báo lỗi
```

**Retry logic** (khi gặp rate limit):
- Delay: 5s → 15s → 30s (3 lần thử)

**Quản lý lịch sử hội thoại:**
- Giữ tối đa `conversation_history_turns` turns (mặc định 20)
- Cắt bớt nếu vượt 15,000 ký tự tổng
- Giữ lại các turns mới nhất

#### Tool Handlers (`brain/tools.py`)

| Tool | Mục đích | Tham số chính |
|------|----------|---------------|
| `search_knowledge` | Tìm kiếm ngữ nghĩa đa nguồn | `query`, `sources[]`, `date_from`, `date_to` |
| `get_jira_issue` | Lấy chi tiết một issue | `issue_key` |
| `list_recent_activity` | Hoạt động gần đây theo thời gian | `days_back`, `sources[]` |
| `get_document_content` | Nội dung đầy đủ Google Doc | `doc_id` hoặc `doc_title` |
| `get_sprint_summary` | Tất cả issues trong sprint | `sprint_name`, `status_filter[]` |
| `search_by_person` | Hoạt động của một thành viên | `person_name`, `topic` |
| `get_issues_with_deadlines` | Issues có due date | `status_filter[]`, `overdue_only` |

**Pipeline xử lý `search_knowledge`:**

```
Query → Query Expansion (2 biến thể)
      ↓
Multi-query Retrieval (ChromaDB cosine similarity)
      ↓
Deduplication (hash nội dung 100 ký tự đầu)
      ↓
Reranking (cross-encoder, nếu bật)
      ↓
Format kết quả (truncate 1500 ký tự)
      ↓
Trả về top-K candidates
```

#### Prompts (`brain/prompts.py`)

**System prompt (`build_system_prompt()`):**
- Inject ngày hôm nay (`today = datetime.now(timezone.utc)`)
- Mô tả nguồn dữ liệu có sẵn
- Yêu cầu luôn gọi tool trước khi trả lời
- Nghiêm cấm bịa đặt keys, tên, ngày tháng
- Tự động phát hiện ngôn ngữ người dùng (tiếng Việt / tiếng Anh)

**Overview question (`OVERVIEW_QUESTION`):**
Prompt 7 mục để tạo báo cáo tổng quan:
1. 📊 Tiến độ & Giai đoạn hiện tại
2. 🗂 Trạng thái Sprint
3. 📅 Milestones & Deadlines
4. 🚧 Blockers & Rủi ro
5. 📝 Nhật ký quyết định & Thay đổi
6. 👥 Phân công công việc
7. ✅ Hành động tiếp theo

---

### 4.3 Storage Layer (storage_layer/)

#### ChromaDB Store (`chroma_store.py`)

**Collection naming:**
- Global (CLI): `telegram_messages`, `jira_issues`, `google_docs`, `unified_knowledge`
- Project-scoped (Web UI): `{slug}__{collection}` — ví dụ: `5__jira_issues`

**Quan trọng — ràng buộc metadata:**
```python
# ChromaDB chỉ chấp nhận: str, int, float, bool
# Không được: None, list, dict
def _sanitize_metadata(meta: dict) -> dict:
    # None → bỏ qua hoàn toàn
    # list → ",".join(str(i) for i in v)
    # dict → str(v)
    # Timestamp → Unix int (không phải ISO string)
```

**Truy vấn:**
```python
# Tìm kiếm semantic
chroma.query(query_text, sources, limit, date_from_unix, date_to_unix)

# Lấy theo metadata (lưu ý: where={} gây lỗi → phải dùng where=None)
chroma.get_by_metadata(collection, where={"field": {"$eq": value}}, limit)

# Lấy theo ID chính xác
chroma.get_by_id(collection, doc_id)
```

#### SQLite Store (`sqlite_store.py`)

Toàn bộ metadata, cấu hình, lịch sử hội thoại, và overviews được lưu trong SQLite tại `storage/brain.db`.

---

### 4.4 API Backend (api/main.py)

FastAPI application phục vụ cả REST API và static Web UI.

**Khởi tạo:**
```python
app = FastAPI(title="Project Brain API")
app.mount("/static", StaticFiles(...))

# Mỗi request tạo ChromaStore mới cho project cụ thể
def get_chroma_for_project(project_id: int) -> ChromaStore:
    return ChromaStore(CHROMA_DIR, project=str(project_id))
```

**Project-brain instance per request** — không có state shared giữa requests.

---

### 4.5 Web UI (ui/index.html)

Single-page application viết bằng Alpine.js thuần (không build step).

**State management (Alpine.js `x-data`):**
```javascript
{
  // Auth
  isLoggedIn: bool,
  loginEmail: string,
  loginPassword: string,

  // Projects
  projects: [],
  activeProject: object | null,
  pendingProjectId: int | null,  // ID đang load (skeleton state)
  activeTab: 'overview' | 'sources' | 'chat' | 'stats' | 'data',

  // Overview
  overviewContent: string | null,
  overviewHistory: [],
  overviewLoading: bool,

  // Chat
  chatHistory: [],
  chatLoading: bool,

  // Sources
  syncingAll: bool,
  ...
}
```

**Authentication:** Client-side only, persisted qua `sessionStorage`.

---

### 4.6 Telegram Bot (bot/)

```
bot/
├── telegram_bot.py    # Application builder, dispatcher
├── handlers.py        # Command handlers (/start, /help, message)
└── formatter.py       # Định dạng HTML (parse_mode=HTML)
```

**Behavior:**
- **DM:** Luôn trả lời
- **Nhóm:** Chỉ trả lời khi được `@mention` hoặc reply vào tin nhắn của bot
- **Parse mode:** HTML (không dùng MarkdownV2 — dễ bị lỗi escape)

---

## 5. Luồng Dữ Liệu

### 5.1 Luồng Đồng Bộ Dữ Liệu (Sync)

```
User → "Sync All" trên Web UI
  ↓
POST /api/projects/{id}/sync-all
  ↓
Với mỗi source đã cấu hình:
  1. Đọc config từ SQLite (credentials, settings)
  2. Lấy connector từ arms/registry.py
  3. connector.sync(project_id, chroma, db)
     ├── Validate config
     ├── Fetch data từ API nguồn
     ├── Parse & transform
     ├── chroma.upsert_*(...)  → ChromaDB
     ├── sqlite.log_ingestion(...) → SQLite
     └── sqlite.set_sync_state(...) → cập nhật cursor
  4. Trả về {ingested, skipped}
  ↓
Synthesize unified knowledge
  arms/synthesizer.py → cross-reference Jira + Telegram
  ↓
Trả về kết quả tổng hợp
```

### 5.2 Luồng Trả Lời Câu Hỏi (Query)

```
User → nhập câu hỏi trong Chat tab
  ↓
POST /api/projects/{id}/query
  body: {question, history[]}
  ↓
Load/tạo conversation_id từ SQLite
  ↓
Load lịch sử 40 turns gần nhất
  ↓
Tạo ProjectBrain(chroma=project_chroma)
  ↓
brain.answer(question, history)
  ↓
[Agentic Loop - tối đa 8 vòng]:
  LLM call → tool calls → tool results → LLM call → ...
  ↓
Lưu (user_question, assistant_answer) vào SQLite
  ↓
Trả về {answer, conversation_id}
  ↓
UI render markdown + cuộn xuống
```

### 5.3 Luồng Tạo Overview

```
User → "Generate Overview"
  ↓
POST /api/projects/{id}/overview
  ↓
brain.answer(OVERVIEW_QUESTION)
  [LLM tự động gọi nhiều tools:]
  - search_knowledge("blockers", "risks", "decisions")
  - get_issues_with_deadlines(overdue_only=false)
  - get_sprint_summary(current_sprint)
  - list_recent_activity(days_back=7)
  - search_by_person(each team member)
  ↓
LLM tổng hợp → Markdown report 7 sections
  ↓
Lưu vào SQLite: project_overviews(project_id, content, generated_at)
  ↓
Trả về {overview, generated_at, id}
  ↓
UI render trong "report card" với styled sections
```

---

## 6. Cơ Sở Dữ Liệu

### 6.1 ChromaDB — Schema Collections

#### `{project}__telegram_messages`

| Field | Type | Mô tả |
|-------|------|-------|
| `message_id` | int | ID tin nhắn Telegram |
| `chat_id` | str | ID nhóm/kênh |
| `chat_name` | str | Tên nhóm |
| `sender_name` | str | Tên người gửi |
| `sender_id` | str | ID người gửi |
| `timestamp` | int | Unix timestamp |
| `source` | str | `telegram_historical` / `telegram_realtime` |
| `has_media` | bool | Có media không |
| `reply_to_id` | int | ID tin nhắn được reply (0 nếu không) |

#### `{project}__jira_issues`

| Field | Type | Mô tả |
|-------|------|-------|
| `issue_key` | str | Ví dụ: `SHIR-6` |
| `summary` | str | Tiêu đề issue |
| `status` | str | To Do / In Progress / Done / ... |
| `priority` | str | High / Medium / Low |
| `assignee` | str | Tên người được giao |
| `reporter` | str | Tên người tạo |
| `sprint_name` | str | Tên sprint |
| `due_date` | str | ISO date `YYYY-MM-DD` |
| `story_points` | float | Story points |
| `created` | int | Unix timestamp |
| `updated` | int | Unix timestamp |
| `resolution` | str | Done / Won't Fix / ... |
| `epic_key` / `epic_name` | str | Thông tin Epic |
| `project_key` | str | Ví dụ: `SHIR` |

#### `{project}__google_docs`

| Field | Type | Mô tả |
|-------|------|-------|
| `doc_id` | str | Google Doc ID |
| `doc_title` | str | Tiêu đề tài liệu |
| `chunk_index` | int | Vị trí chunk trong tài liệu |
| `total_chunks` | int | Tổng số chunks |
| `section_heading` | str | Tiêu đề section (nếu có) |
| `last_modified` | int | Unix timestamp |
| `owner` | str | Email chủ sở hữu |
| `url` | str | Link đến tài liệu |

### 6.2 SQLite — Schema Tables

```sql
-- Dự án
CREATE TABLE projects (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT,
    created_at  TEXT NOT NULL
);

-- Cấu hình nguồn dữ liệu
CREATE TABLE source_config (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   INTEGER NOT NULL,
    source_type  TEXT NOT NULL,           -- "jira", "telegram", ...
    credentials  TEXT NOT NULL,           -- JSON: {api_token, server_url, ...}
    settings     TEXT NOT NULL,           -- JSON: {project_keys, channel_ids, ...}
    enabled      INTEGER DEFAULT 1,
    last_sync_at TEXT,
    last_status  TEXT,                    -- "ok" | "error"
    last_error   TEXT,
    UNIQUE(project_id, source_type)
);

-- Log đồng bộ (deduplication)
CREATE TABLE ingestion_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source_type TEXT NOT NULL,
    source_id   TEXT NOT NULL,            -- e.g. "tg_42" hoặc "SHIR-6"
    project_id  INTEGER,
    ingested_at TEXT NOT NULL,
    UNIQUE(source_type, source_id, project_id)
);

-- Trạng thái đồng bộ (incremental cursor)
CREATE TABLE sync_state (
    source_key   TEXT PRIMARY KEY,        -- e.g. "jira", "telegram_-1001..."
    last_sync_at TEXT,
    extra        TEXT                     -- JSON cho data bổ sung
);

-- Hội thoại
CREATE TABLE conversations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER,
    chat_id    TEXT,
    started_at TEXT NOT NULL
);

-- Lịch sử hội thoại
CREATE TABLE conversation_turns (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role            TEXT NOT NULL,        -- "user" | "assistant"
    content         TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id)
);

-- Báo cáo tổng quan
CREATE TABLE project_overviews (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id   INTEGER NOT NULL,
    content      TEXT NOT NULL,           -- Markdown report
    generated_at TEXT NOT NULL
);
CREATE INDEX idx_overview_project ON project_overviews(project_id, generated_at);
```

---

## 7. API Reference

### 7.1 Projects

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `GET` | `/api/projects` | Danh sách tất cả dự án |
| `POST` | `/api/projects` | Tạo dự án mới |
| `GET` | `/api/projects/{id}` | Chi tiết dự án + stats |
| `DELETE` | `/api/projects/{id}` | Xóa dự án |

**POST `/api/projects`** — Request body:
```json
{
  "name": "Project Shiru",
  "description": "Mobile banking app"
}
```

### 7.2 Sources

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `GET` | `/api/sources/supported` | Danh sách sources + schema cấu hình |
| `GET` | `/api/projects/{id}/sources` | Sources đã cấu hình của dự án |
| `PUT` | `/api/projects/{id}/sources/{type}` | Thêm/cập nhật source |
| `DELETE` | `/api/projects/{id}/sources/{type}` | Xóa source |
| `POST` | `/api/projects/{id}/sources/{type}/sync` | Sync một source |
| `POST` | `/api/projects/{id}/sync-all` | Sync tất cả sources |

**PUT `/api/projects/{id}/sources/{type}`** — Request body:
```json
{
  "credentials": {
    "server_url": "https://company.atlassian.net",
    "username": "email@company.com",
    "api_token": "ATATT3..."
  },
  "settings": {
    "project_keys": "[\"SHIR\"]",
    "incremental": false
  }
}
```

### 7.3 Query (Chat)

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `POST` | `/api/projects/{id}/query` | Đặt câu hỏi |
| `GET` | `/api/projects/{id}/history` | Lịch sử hội thoại |
| `DELETE` | `/api/projects/{id}/history` | Xóa lịch sử |

**POST `/api/projects/{id}/query`** — Request:
```json
{
  "question": "Các task nào đang bị overdue?",
  "history": []
}
```
Response:
```json
{
  "answer": "Có 1 task overdue: **SHIR-6** User Analytics...",
  "conversation_id": 42
}
```

### 7.4 Overview

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `POST` | `/api/projects/{id}/overview` | Tạo overview mới |
| `GET` | `/api/projects/{id}/overview` | Lấy overview mới nhất |
| `GET` | `/api/projects/{id}/overviews` | Danh sách 10 overviews gần nhất |
| `GET` | `/api/projects/{id}/overviews/{ov_id}` | Lấy overview theo ID |

### 7.5 Data

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `GET` | `/api/projects/{id}/data/telegram` | Tin nhắn Telegram đã sync |
| `GET` | `/api/projects/{id}/data/jira` | Issues Jira đã sync |

---

## 8. Cài Đặt & Triển Khai

### 8.1 Cài Đặt

```bash
# 1. Clone repository
git clone <repo-url>
cd project-brain

# 2. Tạo virtual environment (khuyến nghị)
python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# hoặc: .venv\Scripts\activate  # Windows

# 3. Cài dependencies
python3 -m pip install -r requirements.txt

# 4. Cấu hình môi trường
cp .env.example .env
# Chỉnh sửa .env: điền API keys, bot tokens, ...

# 5. Tạo thư mục storage (tự động khi chạy lần đầu)
mkdir -p storage/chroma
```

### 8.2 Khởi Động

**Web UI (cách chủ yếu):**
```bash
python3 -m uvicorn api.main:app --reload --port 8000
```
Truy cập: http://localhost:8000

**Web UI + Telegram Bot cùng lúc:**
```bash
python3 web_main.py --with-bot --port 8000
```

**Chỉ Telegram Bot:**
```bash
python3 main.py
```

### 8.3 Đồng Bộ Dữ Liệu Thủ Công (CLI)

```bash
# Import lịch sử Telegram từ file JSON (Telegram Desktop > Export)
python3 -m scripts.ingest_telegram /path/to/result.json

# Đồng bộ Jira tăng dần
python3 -m scripts.ingest_jira

# Đồng bộ Jira toàn bộ (reset và sync lại từ đầu)
python3 -m scripts.ingest_jira --full

# Đồng bộ Google Docs (lần đầu mở browser OAuth2)
python3 -m scripts.ingest_google_docs

# Test brain qua CLI
python3 -m scripts.run_brain_cli
python3 -m scripts.run_brain_cli "Có task nào overdue không?"
```

### 8.4 Triển Khai Production (Khuyến Nghị)

```bash
# Không dùng --reload
python3 -m uvicorn api.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 1 \
    --log-level info

# Với systemd service (Linux)
# Tạo file /etc/systemd/system/project-brain.service
```

> **Lưu ý:** ChromaDB PersistentClient không thread-safe cho multi-worker. Chạy với `--workers 1`.

---

## 9. Cấu Hình Hệ Thống

File `.env` (dựa trên `.env.example`):

### 9.1 AI Provider

```env
# Chọn provider và model
AI_PROVIDER=anthropic          # anthropic | openai | gemini | groq
BRAIN_MODEL=claude-sonnet-4-6

# API Keys (chỉ điền provider đang dùng)
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
GEMINI_API_KEY=...
GROQ_API_KEY=gsk_...
```

**Các model được hỗ trợ:**

| Provider | Model | Ghi chú |
|----------|-------|---------|
| Anthropic | `claude-sonnet-4-6` | Mặc định, tốt nhất |
| OpenAI | `gpt-4o` | Thay thế mạnh |
| Gemini | `gemini/gemini-2.0-flash` | Cần prefix `gemini/` |
| Groq | `groq/qwen/qwen3-32b` | Nhanh, miễn phí |

### 9.2 Telegram

```env
TELEGRAM_BOT_TOKEN=123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11
TELEGRAM_MONITORED_CHAT_IDS=-1001234567890,-1009876543210

# MTProto (để dùng api_loader - lấy toàn bộ lịch sử)
TELEGRAM_API_ID=12345678
TELEGRAM_API_HASH=abcdef1234567890abcdef1234567890
```

### 9.3 Jira

```env
JIRA_SERVER_URL=https://yourcompany.atlassian.net
JIRA_USERNAME=you@company.com
JIRA_API_TOKEN=ATATT3xFfGF0...
JIRA_PROJECT_KEYS=SHIR,PROJ,BACKEND
```

### 9.4 Google OAuth2

```env
GOOGLE_CREDENTIALS_FILE=credentials.json    # Tải từ Google Cloud Console
GOOGLE_TOKEN_FILE=storage/token.json        # Auto-generated sau lần đầu auth
GOOGLE_DOC_IDS=1BxiMVs0XRA...,1abc2def...
```

> **Lần đầu cài đặt Google:** Chạy `python3 -m scripts.ingest_google_docs` → trình duyệt mở trang xác thực → đăng nhập → token lưu vào `storage/token.json`.

### 9.5 Tuning Hiệu Năng

```env
SEARCH_LIMIT=10              # Số kết quả trả về mỗi search query
CONTENT_MAX_CHARS=1500       # Cắt ngắn nội dung kết quả tìm kiếm
MAX_TOKENS=4096              # Giới hạn output LLM
MAX_TOOL_ITERATIONS=8        # Số vòng lặp tối đa của agent
RERANKER_ENABLED=true        # Bật/tắt cross-encoder reranking
QUERY_EXPANSION_ENABLED=true # Bật/tắt query expansion
CONVERSATION_HISTORY_TURNS=20 # Số turns lịch sử giữ lại
```

---

## 10. Bảo Mật

### 10.1 Lưu Ý Quan Trọng

- **Không commit `.env`** — file `.gitignore` đã loại trừ
- **API Keys** được lưu trong SQLite dưới dạng JSON, không mã hóa — cần bảo vệ file `storage/brain.db`
- **Credentials Google OAuth2** lưu trong `storage/token.json` — không public
- **Login Web UI** — hiện tại là client-side only (demo), cần nâng cấp lên server-side auth cho production

### 10.2 Phạm Vi Quyền Hạn

| Service | Quyền cần thiết |
|---------|----------------|
| Telegram Bot | Đọc tin nhắn trong nhóm được giám sát |
| Jira | `read:jira-work` — chỉ đọc |
| Google OAuth2 | `https://www.googleapis.com/auth/documents.readonly` |
| Slack Bot | `channels:history`, `channels:read` |

---

## 11. Khả Năng Mở Rộng

### 11.1 Thêm Nguồn Dữ Liệu Mới

1. Tạo file `arms/my_source/loader.py` implement `BaseConnector`
2. Đăng ký trong `arms/registry.py` với `credential_fields` và `setting_fields`
3. Thêm `upsert_my_source()` method trong `storage_layer/chroma_store.py` nếu cần collection riêng

### 11.2 Thêm Tool Mới

1. Thêm tool definition vào `TOOL_DEFINITIONS` trong `brain/tools.py` (OpenAI format)
2. Thêm handler method `_my_tool(self, params)` vào class `ToolHandler`
3. Đăng ký trong dispatch dict trong `handle()`

### 11.3 Thay Đổi Model Embedding

Trong `storage_layer/embeddings.py`:
```python
# Hiện tại (local, 384 dims)
model = SentenceTransformer("all-MiniLM-L6-v2")

# Upgrade lên model tốt hơn (local, 768 dims)
model = SentenceTransformer("BAAI/bge-large-en-v1.5")

# OpenAI (cần API key, tốt hơn nhưng tốn tiền)
# Set EMBEDDING_PROVIDER=openai trong .env
```

> **Lưu ý:** Thay đổi model embedding đòi hỏi re-index toàn bộ ChromaDB (xóa `storage/chroma/` và sync lại).

---

*Tài liệu này được duy trì bởi nhóm phát triển Twendee Software.*
