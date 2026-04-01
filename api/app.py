"""FastAPI web interface for Project Brain."""
from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent.parent))

from brain.agent import ProjectBrain
from brain.tools import ToolHandler
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)

# ── Singleton state (initialized on startup) ──────────────────────────────────
_chroma: ChromaStore | None = None
_sqlite: SQLiteStore | None = None
_brain: ProjectBrain | None = None
_settings = None

# Web sessions: session_id -> conversation history list
_sessions: dict = {}


def _get_resources():
    global _chroma, _sqlite, _brain, _settings
    if _brain is None:
        _settings = get_settings()
        _chroma = ChromaStore(_settings.chroma_persist_dir)
        _sqlite = SQLiteStore(_settings.sqlite_db_path)
        _brain = ProjectBrain(_chroma)
    return _chroma, _sqlite, _brain, _settings


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(title="Project Brain", version="1.0")

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
async def root():
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(content=html_path.read_text(encoding="utf-8"))


# ── Models ────────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"


class IngestRequest(BaseModel):
    source: str  # "jira" | "telegram" | "google_docs"
    full_sync: bool = False
    limit: Optional[int] = None


# ── API endpoints ─────────────────────────────────────────────────────────────

@app.get("/api/stats")
async def get_stats():
    try:
        chroma, sqlite, _, settings = _get_resources()
        chroma_stats = chroma.get_collection_stats()
        ingest_stats = sqlite.get_ingestion_stats()
        sync_states = {
            src: sqlite.get_sync_state(src)
            for src in ["jira", "telegram", "google_docs"]
        }
        return {
            "project_name": settings.project_name,
            "model": settings.brain_model,
            "knowledge_base": {
                "telegram_messages": chroma_stats.get("telegram_messages", 0),
                "jira_issues": chroma_stats.get("jira_issues", 0),
                "google_docs_chunks": chroma_stats.get("google_docs", 0),
            },
            "ingestion": ingest_stats,
            "sync_state": {
                src: {
                    "last_sync": s.get("last_sync_at"),
                    "cursor": s.get("last_cursor"),
                }
                for src, s in sync_states.items()
            },
        }
    except Exception as e:
        logger.exception("Stats error")
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/activity")
async def get_activity(days: int = 7, limit: int = 20):
    chroma, _, _, _ = _get_resources()
    tool_handler = ToolHandler(chroma)
    result = tool_handler.handle(
        "list_recent_activity",
        {"days_back": str(days), "limit": limit},
    )
    import json
    return json.loads(result)


@app.get("/api/sprint/{sprint_name}")
async def get_sprint(sprint_name: str):
    chroma, _, _, _ = _get_resources()
    tool_handler = ToolHandler(chroma)
    result = tool_handler.handle("get_sprint_summary", {"sprint_name": sprint_name})
    import json
    return json.loads(result)


@app.post("/api/chat")
async def chat(req: ChatRequest):
    _, _, brain, _ = _get_resources()
    history = _sessions.get(req.session_id, [])

    def run_brain():
        return brain.answer(req.message, conversation_history=history)

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, run_brain)

    # Update history
    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": response})
    # Keep last 40 turns
    _sessions[req.session_id] = history[-40:]

    return {"response": response, "session_id": req.session_id}


@app.delete("/api/chat/{session_id}")
async def clear_session(session_id: str):
    _sessions.pop(session_id, None)
    return {"cleared": session_id}


@app.post("/api/ingest")
async def trigger_ingest(req: IngestRequest):
    """Trigger data ingestion."""
    try:
        chroma, sqlite, _, settings = _get_resources()

        if req.source == "jira":
            from arms.jira.loader import sync_jira
            def _do():
                return sync_jira(
                    chroma=chroma,
                    sqlite=sqlite,
                    server_url=settings.jira_server_url,
                    username=settings.jira_username,
                    api_token=settings.jira_api_token,
                    project_keys=settings.jira_project_keys,
                    incremental=not req.full_sync,
                )
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, _do)
            if "error" in result:
                return JSONResponse(status_code=500, content={"error": result["error"]})
            return {"source": "jira", "ingested": result.get("ingested", 0)}

        elif req.source == "google_docs":
            if not settings.google_doc_ids:
                return JSONResponse(status_code=400, content={
                    "error": "No Google Doc IDs configured. Add GOOGLE_DOC_IDS to .env first."
                })
            from arms.google_docs.loader import sync_google_docs
            def _do():
                return sync_google_docs(
                    chroma=chroma,
                    sqlite=sqlite,
                    doc_ids=settings.google_doc_ids,
                    credentials_file=settings.google_credentials_file,
                    token_file=settings.google_token_file,
                )
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, _do)
            if "error" in result:
                return JSONResponse(status_code=500, content={"error": result["error"]})
            return {"source": "google_docs", "ingested": result.get("ingested", 0)}

        else:
            raise HTTPException(status_code=400, detail=f"Unsupported source: {req.source}")

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Ingest error for source=%s", req.source)
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.get("/api/search")
async def search(q: str, sources: Optional[str] = None, limit: int = 5):
    chroma, _, _, _ = _get_resources()
    tool_handler = ToolHandler(chroma)
    params: dict[str, Any] = {"query": q, "limit": limit}
    if sources:
        params["sources"] = sources.split(",")
    import json
    result = tool_handler.handle("search_knowledge", params)
    return json.loads(result)
