"""ChromaDB wrapper for all three knowledge collections."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import chromadb

from storage_layer.embeddings import get_embedding_function

COLLECTION_TELEGRAM = "telegram_messages"
COLLECTION_JIRA = "jira_issues"
COLLECTION_GDOCS = "google_docs"
COLLECTION_UNIFIED = "unified_knowledge"

ALL_COLLECTIONS = [COLLECTION_TELEGRAM, COLLECTION_JIRA, COLLECTION_GDOCS, COLLECTION_UNIFIED]

# Default project slug used for legacy / bot-only usage
DEFAULT_PROJECT = "default"


def _col_name(project: str, base: str) -> str:
    """Return scoped collection name, e.g. 'myproject_jira_issues'."""
    slug = re.sub(r"[^a-zA-Z0-9_-]", "_", project)[:32]
    return f"{slug}__{base}"


def _to_unix(dt_str: str | None) -> int | None:
    """Parse ISO date string to unix timestamp int."""
    if not dt_str:
        return None
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except Exception:
        return None


def _sanitize_metadata(meta: dict) -> dict:
    """Ensure all metadata values are str/int/float/bool — ChromaDB requirement."""
    clean = {}
    for k, v in meta.items():
        if v is None:
            continue  # Skip None entirely — ChromaDB does not accept None
        if isinstance(v, (str, int, float, bool)):
            clean[k] = v
        elif isinstance(v, list):
            clean[k] = ",".join(str(i) for i in v)
        else:
            clean[k] = str(v)
    return clean


class ChromaStore:
    def __init__(self, persist_dir: str, project: str = DEFAULT_PROJECT):
        Path(persist_dir).mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=persist_dir)
        self._ef = get_embedding_function()
        self._project = project
        # Cache of opened collections
        self._collections: dict[str, chromadb.Collection] = {}
        # Pre-open default collections for this project
        for base in ALL_COLLECTIONS:
            self._col(base)

    def _col(self, base_name: str) -> chromadb.Collection:
        """Get (or create) the project-scoped collection for base_name."""
        scoped = _col_name(self._project, base_name)
        if scoped not in self._collections:
            self._collections[scoped] = self._client.get_or_create_collection(
                scoped, embedding_function=self._ef
            )
        return self._collections[scoped]

    @property
    def project(self) -> str:
        return self._project

    # ── Upsert helpers ───────────────────────────────────────────────────────

    def upsert_telegram_message(
        self,
        message_id: int,
        chat_id: str,
        chat_name: str,
        sender_name: str,
        sender_id: str,
        text: str,
        timestamp: int,
        source: str = "telegram_historical",
        reply_to_id: int | None = None,
        has_media: bool = False,
        media_type: str | None = None,
    ) -> None:
        if not text.strip():
            return
        doc_id = f"tg_{chat_id}_{message_id}"
        meta = _sanitize_metadata(
            {
                "message_id": message_id,
                "chat_id": chat_id,
                "chat_name": chat_name,
                "sender_name": sender_name,
                "sender_id": sender_id,
                "timestamp": timestamp,
                "date_str": datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat(),
                "reply_to_id": reply_to_id if reply_to_id else 0,
                "source": source,
                "has_media": has_media,
                "media_type": media_type or "",
            }
        )
        self._col(COLLECTION_TELEGRAM).upsert(ids=[doc_id], documents=[text], metadatas=[meta])

    def upsert_jira_issue(
        self,
        issue_key: str,
        issue_id: str,
        summary: str,
        description: str,
        comments: list[str],
        status: str,
        issue_type: str,
        priority: str,
        assignee: str | None,
        reporter: str,
        created: int,
        updated: int,
        sprint_name: str | None,
        sprint_id: str | None,
        labels: list[str],
        project_key: str,
        url: str,
        due_date: str | None = None,
        story_points: float | None = None,
        epic_key: str | None = None,
        epic_name: str | None = None,
        resolution: str | None = None,
    ) -> None:
        # Build structured header so key fields are searchable as text
        header_lines = [f"[{issue_key}] {summary}"]
        header_lines.append(f"Status: {status}")
        if resolution:
            header_lines.append(f"Resolution: {resolution}")
        if due_date:
            header_lines.append(f"Due date: {due_date}")
        if assignee:
            header_lines.append(f"Assignee: {assignee}")
        if sprint_name:
            header_lines.append(f"Sprint: {sprint_name}")
        if epic_name:
            header_lines.append(f"Epic: {epic_name}")
        if story_points is not None:
            header_lines.append(f"Story points: {story_points}")

        doc_parts = ["\n".join(header_lines)]
        if description:
            doc_parts.append(description)
        if comments:
            doc_parts.append("Comments:\n" + "\n---\n".join(comments))
        document = "\n\n".join(doc_parts)

        doc_id = f"jira_{issue_key}"
        meta = _sanitize_metadata(
            {
                "issue_key": issue_key,
                "issue_id": issue_id,
                "summary": summary,
                "status": status,
                "issue_type": issue_type,
                "priority": priority,
                "assignee": assignee or "",
                "reporter": reporter,
                "created": created,
                "updated": updated,
                "sprint_name": sprint_name or "",
                "sprint_id": sprint_id or "",
                "labels": ",".join(labels),
                "project_key": project_key,
                "url": url,
                "due_date": due_date or "",
                "story_points": story_points if story_points is not None else 0,
                "epic_key": epic_key or "",
                "epic_name": epic_name or "",
                "resolution": resolution or "",
            }
        )
        self._col(COLLECTION_JIRA).upsert(ids=[doc_id], documents=[document], metadatas=[meta])

    def upsert_gdoc_chunks(
        self,
        doc_id: str,
        doc_title: str,
        chunks: list[tuple[str, str | None]],  # (text, section_heading)
        last_modified: int,
        owner: str,
        url: str,
    ) -> None:
        # Delete old chunks for this doc first
        existing = self._col(COLLECTION_GDOCS).get(where={"doc_id": {"$eq": doc_id}})
        if existing and existing["ids"]:
            self._col(COLLECTION_GDOCS).delete(ids=existing["ids"])

        ids, docs, metas = [], [], []
        for i, (text, heading) in enumerate(chunks):
            if not text.strip():
                continue
            ids.append(f"gdoc_{doc_id}_chunk_{i}")
            docs.append(text)
            metas.append(
                _sanitize_metadata(
                    {
                        "doc_id": doc_id,
                        "doc_title": doc_title,
                        "chunk_index": i,
                        "total_chunks": len(chunks),
                        "section_heading": heading or "",
                        "last_modified": last_modified,
                        "owner": owner,
                        "url": url,
                    }
                )
            )
        if ids:
            self._col(COLLECTION_GDOCS).upsert(ids=ids, documents=docs, metadatas=metas)

    def upsert_unified_document(
        self,
        doc_id: str,
        content: str,
        metadata: dict,
    ) -> None:
        """Store a synthesized unified document combining multiple sources."""
        clean_meta = _sanitize_metadata(metadata)
        self._col(COLLECTION_UNIFIED).upsert(
            ids=[doc_id],
            documents=[content],
            metadatas=[clean_meta],
        )

    # ── Query ────────────────────────────────────────────────────────────────

    def query(
        self,
        query_text: str,
        sources: list[str] | None = None,
        limit: int = 5,
        date_from_unix: int | None = None,
        date_to_unix: int | None = None,
        extra_where: dict | None = None,
    ) -> list[dict[str, Any]]:
        """Semantic search across requested collections. Returns merged list sorted by distance."""
        target_sources = sources if sources else ALL_COLLECTIONS
        all_results: list[dict[str, Any]] = []

        for col_name in target_sources:
            if col_name not in ALL_COLLECTIONS:
                continue
            col = self._col(col_name)
            count = col.count()
            if count == 0:
                continue

            where = self._build_where(col_name, date_from_unix, date_to_unix, extra_where)
            try:
                res = col.query(
                    query_texts=[query_text],
                    n_results=min(limit, count),
                    where=where if where else None,
                    include=["documents", "metadatas", "distances"],
                )
            except Exception:
                continue

            for doc, meta, dist in zip(
                res["documents"][0], res["metadatas"][0], res["distances"][0]
            ):
                all_results.append(
                    {"source": col_name, "document": doc, "metadata": meta, "distance": dist}
                )

        all_results.sort(key=lambda x: x["distance"])
        return all_results[:limit * len(target_sources)]

    def _build_where(
        self,
        col_name: str,
        date_from_unix: int | None,
        date_to_unix: int | None,
        extra_where: dict | None,
    ) -> dict | None:
        conditions = []
        ts_field = "timestamp" if col_name in (COLLECTION_TELEGRAM,) else "updated"

        if date_from_unix:
            conditions.append({ts_field: {"$gte": date_from_unix}})
        if date_to_unix:
            conditions.append({ts_field: {"$lte": date_to_unix}})
        if extra_where:
            conditions.append(extra_where)

        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def get_by_id(self, collection: str, doc_id: str) -> dict | None:
        res = self._col(collection).get(ids=[doc_id], include=["documents", "metadatas"])
        if not res["ids"]:
            return None
        return {"id": res["ids"][0], "document": res["documents"][0], "metadata": res["metadatas"][0]}

    def get_by_metadata(
        self, collection: str, where: dict, limit: int = 50
    ) -> list[dict[str, Any]]:
        col = self._col(collection)
        count = col.count()
        if count == 0:
            return []
        try:
            res = col.get(
                where=where if where else None,
                limit=min(limit, count),
                include=["documents", "metadatas"],
            )
        except Exception:
            return []
        return [
            {"id": i, "document": d, "metadata": m}
            for i, d, m in zip(res["ids"], res["documents"], res["metadatas"])
        ]

    def get_collection_stats(self) -> dict[str, int]:
        return {name: self._col(name).count() for name in ALL_COLLECTIONS}

    @classmethod
    def for_project(cls, persist_dir: str, project_id: int) -> "ChromaStore":
        """Factory: create a ChromaStore scoped to a numeric project ID."""
        return cls(persist_dir, project=str(project_id))
