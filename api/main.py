"""FastAPI backend for the Project Brain multi-project UI."""
from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from arms.google_auth import parse_ids
from arms.registry import get_connector, SUPPORTED_SOURCES
from arms.synthesizer import synthesize_unified_knowledge
from brain.agent import ProjectBrain
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

app = FastAPI(title="Project Brain UI", version="1.0.0")

# ── Shared storage (initialized lazily) ──────────────────────────────────────

_sqlite: SQLiteStore | None = None
_settings = None


def get_db() -> SQLiteStore:
    global _sqlite, _settings
    if _sqlite is None:
        _settings = get_settings()
        _sqlite = SQLiteStore(_settings.sqlite_db_path)
    return _sqlite


def get_chroma_for_project(project_id: int) -> ChromaStore:
    s = get_settings()
    return ChromaStore.for_project(s.chroma_persist_dir, project_id)


# ── Pydantic models ───────────────────────────────────────────────────────────

class ProjectCreate(BaseModel):
    name: str
    description: str = ""


class SourceConfigCreate(BaseModel):
    source_type: str
    credentials: dict[str, Any] = {}
    settings: dict[str, Any] = {}
    enabled: bool = True


class QueryRequest(BaseModel):
    question: str
    history: list[dict[str, str]] = []
    conversation_id: Optional[int] = None


# ── Project routes ────────────────────────────────────────────────────────────

@app.get("/api/projects")
def list_projects():
    db = get_db()
    projects = db.list_projects()
    # Attach source count to each project
    for p in projects:
        sources = db.list_source_configs(p["id"])
        p["source_count"] = len(sources)
    return projects


@app.post("/api/projects", status_code=201)
def create_project(body: ProjectCreate):
    db = get_db()
    pid = db.create_project(body.name, body.description)
    return db.get_project(pid)


@app.get("/api/projects/{project_id}")
def get_project(project_id: int):
    db = get_db()
    project = db.get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    project["sources"] = db.list_source_configs(project_id)
    # Attach chroma stats
    try:
        chroma = get_chroma_for_project(project_id)
        project["stats"] = chroma.get_collection_stats()
    except Exception:
        project["stats"] = {}
    return project


@app.delete("/api/projects/{project_id}", status_code=204)
def delete_project(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    db.delete_project(project_id)


# ── Source config routes ──────────────────────────────────────────────────────

@app.get("/api/sources/supported")
def list_supported_sources():
    return SUPPORTED_SOURCES


@app.get("/api/projects/{project_id}/sources")
def list_project_sources(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    return db.list_source_configs(project_id)


@app.put("/api/projects/{project_id}/sources/{source_type}")
def upsert_source(project_id: int, source_type: str, body: SourceConfigCreate):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    # Validate before saving
    try:
        connector = get_connector(source_type, body.credentials, body.settings)
        connector.validate_config()
    except ValueError as e:
        raise HTTPException(400, str(e))
    db.upsert_source_config(project_id, source_type, body.credentials, body.settings, body.enabled)
    if source_type == "telegram":
        if body.credentials.get("bot_token"):
            _update_env("TELEGRAM_BOT_TOKEN", body.credentials["bot_token"])
        if body.settings.get("chat_ids"):
            ids = ",".join(parse_ids(body.settings["chat_ids"]))
            _update_env("TELEGRAM_MONITORED_CHAT_IDS", ids)
    return db.get_source_config(project_id, source_type)


@app.delete("/api/projects/{project_id}/sources/{source_type}", status_code=204)
def delete_source(project_id: int, source_type: str):
    db = get_db()
    db.delete_source_config(project_id, source_type)


@app.post("/api/projects/{project_id}/sources/{source_type}/sync")
def sync_source(project_id: int, source_type: str, force: bool = False):
    db = get_db()
    config = db.get_source_config(project_id, source_type)
    if not config:
        raise HTTPException(404, f"Source '{source_type}' not configured for this project")

    if force:
        # Clear stale ingestion log and reset sync cursor so all data is re-fetched
        cleared = db.clear_ingestion_log(source_type)
        if source_type == "telegram":
            s = get_settings()
            for chat_id in (s.telegram_monitored_chat_ids or []):
                db.set_sync_state(f"telegram_{chat_id}", last_cursor="0")
        elif source_type == "jira":
            db.set_sync_state("jira", last_cursor=None)

    chroma = get_chroma_for_project(project_id)

    try:
        connector = get_connector(source_type, config["credentials"], config["settings"])
        result = connector.sync(project_id, chroma, db)
        db.update_source_sync_status(project_id, source_type, "ok")
        extra = {"force_cleared": cleared} if force else {}
        return {"status": "ok", "result": {**result, **extra}}
    except Exception as e:
        error_msg = str(e)
        db.update_source_sync_status(project_id, source_type, "error", error_msg)
        raise HTTPException(500, f"Sync failed: {error_msg}")


@app.post("/api/projects/{project_id}/sync-all")
def sync_all_sources(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")

    chroma = get_chroma_for_project(project_id)
    sources = db.list_source_configs(project_id)
    results = {}

    for source in sources:
        if not source["enabled"]:
            continue
        stype = source["source_type"]
        try:
            connector = get_connector(stype, source["credentials"], source["settings"])
            results[stype] = {"status": "ok", "result": connector.sync(project_id, chroma, db)}
        except Exception as e:
            results[stype] = {"status": "error", "error": str(e)}

    # Synthesize unified knowledge from Jira + Telegram
    try:
        synth_result = synthesize_unified_knowledge(chroma, db)
        results["unified_synthesis"] = synth_result
    except Exception as e:
        results["unified_synthesis_error"] = str(e)

    return results


# ── Source data routes ────────────────────────────────────────────────────────

@app.get("/api/projects/{project_id}/data/telegram")
def get_telegram_messages(project_id: int, limit: int = 200):
    """Return Telegram messages from ChromaDB.

    Reads from the project-scoped collection first; falls back to the global
    collection if the project-scoped one has fewer messages (e.g. messages
    ingested via the CLI ingest_telegram_api script land in the global store).
    """
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")

    s = get_settings()

    # Collect messages from both project-scoped and global collections
    def _read_col(chroma_instance) -> list[dict]:
        col = chroma_instance._col("telegram_messages")
        count = col.count()
        if count == 0:
            return []
        res = col.get(limit=count, include=["documents", "metadatas"])
        return [
            {"text": doc, **meta}
            for doc, meta in zip(res["documents"], res["metadatas"])
        ]

    project_msgs = _read_col(get_chroma_for_project(project_id))
    global_msgs  = _read_col(ChromaStore(s.chroma_persist_dir))

    # Merge by doc_id (tg_{chat_id}_{msg_id}), preferring project-scoped entries
    seen: dict[str, dict] = {}
    for msg in global_msgs:
        key = f"{msg.get('chat_id','')}_{msg.get('message_id','')}"
        seen[key] = msg
    for msg in project_msgs:
        key = f"{msg.get('chat_id','')}_{msg.get('message_id','')}"
        seen[key] = msg

    messages = sorted(seen.values(), key=lambda m: m.get("timestamp", 0), reverse=True)
    return {"messages": messages[:limit], "total": len(messages)}


@app.get("/api/projects/{project_id}/data/jira")
def get_jira_issues(project_id: int, limit: int = 200):
    """Return Jira issues from ChromaDB (project-scoped + global merged)."""
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")

    s = get_settings()

    def _read_col(chroma_instance) -> list[dict]:
        col = chroma_instance._col("jira_issues")
        count = col.count()
        if count == 0:
            return []
        res = col.get(limit=count, include=["documents", "metadatas"])
        return [{"document": doc, **meta} for doc, meta in zip(res["documents"], res["metadatas"])]

    project_issues = _read_col(get_chroma_for_project(project_id))
    global_issues  = _read_col(ChromaStore(s.chroma_persist_dir))

    seen: dict[str, dict] = {}
    for issue in global_issues:
        seen[issue.get("issue_key", issue.get("issue_id", ""))] = issue
    for issue in project_issues:
        seen[issue.get("issue_key", issue.get("issue_id", ""))] = issue

    all_issues = sorted(seen.values(), key=lambda i: i.get("updated", 0), reverse=True)
    return {"issues": all_issues[:limit], "total": len(all_issues)}


# ── Project Overview routes ───────────────────────────────────────────────────

@app.get("/api/projects/{project_id}/overview")
def get_overview(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    overview = db.get_latest_overview(project_id)
    if not overview:
        return {"overview": None, "generated_at": None, "id": None}
    return {"overview": overview["content"], "generated_at": overview["generated_at"], "id": overview["id"]}


@app.get("/api/projects/{project_id}/overviews")
def list_overviews(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    return db.list_overviews(project_id)


@app.get("/api/projects/{project_id}/overviews/{overview_id}")
def get_overview_by_id(project_id: int, overview_id: int):
    db = get_db()
    ov = db.get_overview_by_id(overview_id)
    if not ov or ov["project_id"] != project_id:
        raise HTTPException(404, "Overview not found")
    return ov


@app.post("/api/projects/{project_id}/overview", status_code=201)
def generate_overview(project_id: int):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")

    from brain.prompts import OVERVIEW_QUESTION
    chroma = get_chroma_for_project(project_id)
    brain = ProjectBrain(chroma=chroma)
    try:
        content = brain.answer(OVERVIEW_QUESTION)
    except Exception as e:
        raise HTTPException(500, f"Overview generation failed: {str(e)}")

    overview_id = db.save_overview(project_id, content)
    overview = db.get_overview_by_id(overview_id)
    return {"overview": overview["content"], "generated_at": overview["generated_at"], "id": overview["id"]}


# ── Query / Chat route ────────────────────────────────────────────────────────

def _web_chat_id(project_id: int) -> str:
    return f"web_{project_id}"


@app.get("/api/projects/{project_id}/history")
def get_chat_history(project_id: int, conversation_id: Optional[int] = None):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")
    chat_id = _web_chat_id(project_id)
    if conversation_id is None:
        # Return latest conversation
        conv_id = db.get_latest_conversation_id(chat_id, "web_user")
    else:
        conv_id = conversation_id
    if conv_id is None:
        return {"conversation_id": None, "turns": []}
    turns = db.get_turns(conv_id, limit=200)
    return {"conversation_id": conv_id, "turns": turns}


@app.delete("/api/projects/{project_id}/history", status_code=204)
def clear_chat_history(project_id: int):
    """Start a fresh conversation (old turns are kept in DB but a new conversation is created next query)."""
    db = get_db()
    db.clear_web_conversation(_web_chat_id(project_id))


@app.post("/api/projects/{project_id}/query")
def query_project(project_id: int, body: QueryRequest):
    db = get_db()
    if not db.get_project(project_id):
        raise HTTPException(404, "Project not found")

    chat_id = _web_chat_id(project_id)
    # Reuse existing conversation or create new one
    if body.conversation_id:
        conv_id = body.conversation_id
    else:
        conv_id = db.get_or_create_conversation(chat_id, "web_user")

    # Load persisted history for context (ignore client-sent history)
    history = db.get_turns(conv_id, limit=40)

    chroma = get_chroma_for_project(project_id)
    brain = ProjectBrain(chroma=chroma)
    try:
        answer = brain.answer(body.question, conversation_history=history)
    except Exception as e:
        raise HTTPException(500, f"Query failed: {str(e)}")

    # Persist the new turn
    db.add_turn(conv_id, "user", body.question)
    db.add_turn(conv_id, "assistant", answer)

    return {"answer": answer, "conversation_id": conv_id}


# ── .env helper ───────────────────────────────────────────────────────────────

def _update_env(key: str, value: str) -> None:
    """Write or update a KEY=value line in .env without touching other lines."""
    env_path = Path(".env")
    lines = env_path.read_text().splitlines(keepends=True) if env_path.exists() else []
    for i, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[i] = f"{key}={value}\n"
            env_path.write_text("".join(lines))
            return
    with open(env_path, "a") as f:
        f.write(f"\n{key}={value}\n")


# ── Serve UI ──────────────────────────────────────────────────────────────────

UI_DIR = Path(__file__).parent.parent / "ui"

@app.get("/", response_class=FileResponse)
def serve_ui():
    return FileResponse(UI_DIR / "index.html")
