"""SQLite store for metadata, sync state, and conversation history."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    def __init__(self, db_path: str):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.db_path = db_path
        self._init_schema()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        return conn

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS projects (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    name        TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    created_at  TEXT NOT NULL,
                    updated_at  TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS source_configs (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
                    source_type  TEXT NOT NULL,
                    credentials  TEXT DEFAULT '{}',
                    settings     TEXT DEFAULT '{}',
                    enabled      INTEGER DEFAULT 1,
                    last_sync_at TEXT,
                    last_status  TEXT DEFAULT 'never',
                    last_error   TEXT,
                    UNIQUE(project_id, source_type)
                );

                CREATE TABLE IF NOT EXISTS ingestion_log (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id  INTEGER,
                    source      TEXT NOT NULL,
                    source_id   TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    chunk_count INTEGER DEFAULT 1,
                    status      TEXT DEFAULT 'ok',
                    error_msg   TEXT,
                    UNIQUE(project_id, source, source_id)
                );

                CREATE TABLE IF NOT EXISTS sync_state (
                    project_id   INTEGER NOT NULL DEFAULT 0,
                    source       TEXT NOT NULL,
                    last_sync_at TEXT,
                    last_cursor  TEXT,
                    metadata     TEXT,
                    PRIMARY KEY (project_id, source)
                );

                CREATE TABLE IF NOT EXISTS project_overviews (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id   INTEGER NOT NULL,
                    content      TEXT NOT NULL,
                    generated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_overview_project
                    ON project_overviews(project_id, generated_at);

                CREATE TABLE IF NOT EXISTS conversations (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_chat_id TEXT NOT NULL,
                    telegram_user_id TEXT NOT NULL,
                    started_at       TEXT NOT NULL,
                    last_active_at   TEXT NOT NULL,
                    message_count    INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS conversation_turns (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
                    role            TEXT NOT NULL,
                    content         TEXT NOT NULL,
                    tool_calls      TEXT,
                    created_at      TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_conv_chat
                    ON conversations(telegram_chat_id, telegram_user_id);
                CREATE INDEX IF NOT EXISTS idx_turns_conv
                    ON conversation_turns(conversation_id);
                CREATE INDEX IF NOT EXISTS idx_ingest_source
                    ON ingestion_log(source, source_id);
            """)
            self._migrate(conn)

    def _migrate(self, conn: sqlite3.Connection) -> None:
        """Add columns that may be missing in databases created by older versions."""
        existing = {
            row[1]
            for row in conn.execute("PRAGMA table_info(sync_state)").fetchall()
        }
        if "project_id" not in existing:
            conn.execute(
                "ALTER TABLE sync_state ADD COLUMN project_id INTEGER NOT NULL DEFAULT 0"
            )

        existing_log = {
            row[1]
            for row in conn.execute("PRAGMA table_info(ingestion_log)").fetchall()
        }
        if "project_id" not in existing_log:
            conn.execute(
                "ALTER TABLE ingestion_log ADD COLUMN project_id INTEGER DEFAULT 0"
            )

    # ── Projects ──────────────────────────────────────────────────────────────

    def create_project(self, name: str, description: str = "") -> int:
        now = _now_iso()
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO projects(name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (name, description, now, now),
            )
            return cur.lastrowid

    def get_project(self, project_id: int) -> dict | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            return dict(row) if row else None

    def list_projects(self) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()
            return [dict(r) for r in rows]

    def delete_project(self, project_id: int) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM projects WHERE id=?", (project_id,))

    # ── Source configs ────────────────────────────────────────────────────────

    def upsert_source_config(
        self,
        project_id: int,
        source_type: str,
        credentials: dict | None = None,
        settings: dict | None = None,
        enabled: bool = True,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO source_configs(project_id, source_type, credentials, settings, enabled)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(project_id, source_type) DO UPDATE SET
                    credentials = excluded.credentials,
                    settings    = excluded.settings,
                    enabled     = excluded.enabled
                """,
                (
                    project_id,
                    source_type,
                    json.dumps(credentials or {}),
                    json.dumps(settings or {}),
                    1 if enabled else 0,
                ),
            )

    def get_source_config(self, project_id: int, source_type: str) -> dict | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM source_configs WHERE project_id=? AND source_type=?",
                (project_id, source_type),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["credentials"] = json.loads(d["credentials"] or "{}")
            d["settings"] = json.loads(d["settings"] or "{}")
            return d

    def list_source_configs(self, project_id: int) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM source_configs WHERE project_id=?", (project_id,)
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["credentials"] = json.loads(d["credentials"] or "{}")
                d["settings"] = json.loads(d["settings"] or "{}")
                result.append(d)
            return result

    def update_source_sync_status(
        self,
        project_id: int,
        source_type: str,
        status: str,
        error: str | None = None,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                UPDATE source_configs SET last_sync_at=?, last_status=?, last_error=?
                WHERE project_id=? AND source_type=?
                """,
                (_now_iso(), status, error, project_id, source_type),
            )

    def delete_source_config(self, project_id: int, source_type: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM source_configs WHERE project_id=? AND source_type=?",
                (project_id, source_type),
            )

    # ── Ingestion log ─────────────────────────────────────────────────────────

    def log_ingestion(
        self,
        source: str,
        source_id: str,
        chunk_count: int = 1,
        status: str = "ok",
        error_msg: str | None = None,
        project_id: int = 0,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO ingestion_log(project_id, source, source_id, ingested_at, chunk_count, status, error_msg)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id, source, source_id) DO UPDATE SET
                    ingested_at = excluded.ingested_at,
                    chunk_count = excluded.chunk_count,
                    status = excluded.status,
                    error_msg = excluded.error_msg
                """,
                (project_id, source, source_id, _now_iso(), chunk_count, status, error_msg),
            )

    def is_ingested(self, source: str, source_id: str, project_id: int = 0) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM ingestion_log WHERE project_id=? AND source=? AND source_id=? AND status='ok'",
                (project_id, source, source_id),
            ).fetchone()
            return row is not None

    def clear_ingestion_log(self, source: str) -> int:
        """Delete all ingestion_log entries for a source. Returns number of rows deleted."""
        with self._conn() as conn:
            cur = conn.execute("DELETE FROM ingestion_log WHERE source=?", (source,))
            return cur.rowcount

    def get_ingestion_stats(self, project_id: int = 0) -> dict[str, Any]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT source, COUNT(*) as cnt, SUM(chunk_count) as total_chunks "
                "FROM ingestion_log WHERE status='ok' AND project_id=? GROUP BY source",
                (project_id,),
            ).fetchall()
            return {r["source"]: {"documents": r["cnt"], "chunks": r["total_chunks"]} for r in rows}

    # ── Sync state ────────────────────────────────────────────────────────────

    def get_sync_state(self, source: str, project_id: int = 0) -> dict[str, Any]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM sync_state WHERE project_id=? AND source=?", (project_id, source)
            ).fetchone()
            if not row:
                return {"source": source, "last_sync_at": None, "last_cursor": None, "metadata": {}}
            return {
                "source": row["source"],
                "last_sync_at": row["last_sync_at"],
                "last_cursor": row["last_cursor"],
                "metadata": json.loads(row["metadata"] or "{}"),
            }

    def set_sync_state(
        self,
        source: str,
        last_sync_at: str | None = None,
        last_cursor: str | None = None,
        metadata: dict | None = None,
        project_id: int = 0,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO sync_state(project_id, source, last_sync_at, last_cursor, metadata)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(project_id, source) DO UPDATE SET
                    last_sync_at = excluded.last_sync_at,
                    last_cursor  = excluded.last_cursor,
                    metadata     = excluded.metadata
                """,
                (project_id, source, last_sync_at or _now_iso(), last_cursor, json.dumps(metadata or {})),
            )

    # ── Project overviews ─────────────────────────────────────────────────────

    def save_overview(self, project_id: int, content: str) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO project_overviews(project_id, content, generated_at) VALUES (?, ?, ?)",
                (project_id, content, _now_iso()),
            )
            return cur.lastrowid

    def get_latest_overview(self, project_id: int) -> "dict | None":
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project_overviews WHERE project_id=? ORDER BY generated_at DESC LIMIT 1",
                (project_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_overviews(self, project_id: int, limit: int = 10) -> "list[dict]":
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, project_id, generated_at, substr(content,1,200) as preview "
                "FROM project_overviews WHERE project_id=? ORDER BY generated_at DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_overview_by_id(self, overview_id: int) -> "dict | None":
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM project_overviews WHERE id=?", (overview_id,)
            ).fetchone()
            return dict(row) if row else None

    # ── Conversations ────────────────────────────────────────────────────────

    def get_latest_conversation_id(self, chat_id: str, user_id: str) -> "int | None":
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM conversations WHERE telegram_chat_id=? AND telegram_user_id=? "
                "ORDER BY last_active_at DESC LIMIT 1",
                (chat_id, user_id),
            ).fetchone()
            return row["id"] if row else None

    def clear_web_conversation(self, chat_id: str) -> None:
        """Delete all conversations (and their turns) for a web project chat."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id FROM conversations WHERE telegram_chat_id=?", (chat_id,)
            ).fetchall()
            for row in rows:
                conn.execute("DELETE FROM conversation_turns WHERE conversation_id=?", (row["id"],))
            conn.execute("DELETE FROM conversations WHERE telegram_chat_id=?", (chat_id,))

    def get_or_create_conversation(self, chat_id: str, user_id: str) -> int:
        """Returns conversation id. Creates one if none exists for this chat+user."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT id FROM conversations WHERE telegram_chat_id=? AND telegram_user_id=? "
                "ORDER BY last_active_at DESC LIMIT 1",
                (chat_id, user_id),
            ).fetchone()
            if row:
                return row["id"]
            cur = conn.execute(
                "INSERT INTO conversations(telegram_chat_id, telegram_user_id, started_at, last_active_at) "
                "VALUES (?, ?, ?, ?)",
                (chat_id, user_id, _now_iso(), _now_iso()),
            )
            return cur.lastrowid

    def add_turn(
        self,
        conversation_id: int,
        role: str,
        content: str,
        tool_calls: list | None = None,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO conversation_turns(conversation_id, role, content, tool_calls, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    conversation_id,
                    role,
                    content,
                    json.dumps(tool_calls) if tool_calls else None,
                    _now_iso(),
                ),
            )
            conn.execute(
                "UPDATE conversations SET last_active_at=?, message_count=message_count+1 WHERE id=?",
                (_now_iso(), conversation_id),
            )

    def get_turns(self, conversation_id: int, limit: int = 40) -> list[dict[str, str]]:
        """Returns last N turns as list of {role, content} dicts for Claude messages."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT role, content FROM conversation_turns "
                "WHERE conversation_id=? ORDER BY id DESC LIMIT ?",
                (conversation_id, limit),
            ).fetchall()
        # Return in chronological order
        return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]
