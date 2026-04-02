"""Tool definitions and handlers for the Project Brain Claude agent."""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from typing import Any

from storage_layer.chroma_store import (
    ChromaStore,
    COLLECTION_TELEGRAM,
    COLLECTION_JIRA,
    COLLECTION_GDOCS,
    COLLECTION_UNIFIED,
)

# ── Tool definitions (OpenAI/LiteLLM format — works with all providers) ───────

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "search_knowledge",
            "description": (
                "Perform a semantic search across the project knowledge base. "
                "Use this as the primary tool to find information about decisions, "
                "discussions, tasks, risks, or documentation. "
                "Search all sources by default, or restrict to specific ones."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Natural language search query. Be specific.",
                    },
                    "sources": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["telegram_messages", "jira_issues", "google_docs", "unified_knowledge"],
                        },
                        "description": "Sources to search. Omit to search all.",
                    },
                    "date_from": {
                        "type": "string",
                        "description": "Optional ISO date filter e.g. '2025-01-01'.",
                    },
                    "date_to": {
                        "type": "string",
                        "description": "Optional ISO date filter. Only include results before this date.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_jira_issue",
            "description": (
                "Retrieve full details of a specific Jira issue by its key. "
                "Use when the user references a specific ticket."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "issue_key": {
                        "type": "string",
                        "description": "The Jira issue key, e.g. 'PROJ-123'.",
                    }
                },
                "required": ["issue_key"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_recent_activity",
            "description": (
                "Get a chronological list of recent project activity. "
                "Use for questions like 'what happened last week' or 'recent updates'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sources": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            "enum": ["telegram_messages", "jira_issues", "google_docs"],
                        },
                        "description": "Sources to include. Default all.",
                    },
                    "days_back": {
                        "type": "string",
                        "description": "How many days back to look, as a number string e.g. '7'. Default 7.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_document_content",
            "description": (
                "Retrieve the full content of a Google Doc by its ID or title."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "doc_id": {
                        "type": "string",
                        "description": "The Google Doc ID. Provide if known.",
                    },
                    "doc_title": {
                        "type": "string",
                        "description": "Document title to search for.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_sprint_summary",
            "description": (
                "Get all Jira issues in a specific sprint, grouped by status."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sprint_name": {
                        "type": "string",
                        "description": "Sprint name or partial name (case-insensitive).",
                    },
                    "status_filter": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional: only return issues with these statuses.",
                    },
                },
                "required": ["sprint_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_by_person",
            "description": (
                "Find all project activity related to a specific team member. "
                "Use for 'what is [name] working on' or 'what did [name] say about X'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "person_name": {
                        "type": "string",
                        "description": "Person's name or username (partial match).",
                    },
                    "topic": {
                        "type": "string",
                        "description": "Optional topic to narrow search.",
                    },
                },
                "required": ["person_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_issues_with_deadlines",
            "description": (
                "Return all Jira issues that have a due date set, sorted by due date. "
                "Use this for questions about milestones, deadlines, overdue tasks, or upcoming deliverables."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "status_filter": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional: only return issues with these statuses e.g. ['In Progress', 'To Do'].",
                    },
                    "overdue_only": {
                        "type": "boolean",
                        "description": "If true, only return issues whose due date is in the past.",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_project_stats",
            "description": (
                "Get high-level project statistics and knowledge base overview."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]


# ── Tool handlers ─────────────────────────────────────────────────────────────

def _iso_to_unix(date_str: str | None) -> int | None:
    if not date_str:
        return None
    try:
        dt = datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp())
    except Exception:
        return None


def _format_result(result: dict, max_chars: int = 1500) -> dict:
    """Convert a raw ChromaDB result to a clean dict for the LLM."""
    return {
        "source": result["source"],
        "content": result["document"][:max_chars],
        "metadata": {
            k: v for k, v in result["metadata"].items()
            if k not in ("chunk_index", "total_chunks")
        },
        "relevance_score": round(result.get("reranker_score", 1 - result.get("distance", 0)), 3),
    }


class ToolHandler:
    def __init__(self, chroma: ChromaStore, model: str = "", settings=None):
        self.chroma = chroma
        self.model = model
        self._settings = settings
        self._content_max_chars = getattr(settings, "content_max_chars", 1500) if settings else 1500
        self._search_limit = getattr(settings, "search_limit", 10) if settings else 10
        self._reranker_enabled = getattr(settings, "reranker_enabled", True) if settings else True
        self._query_expansion_enabled = getattr(settings, "query_expansion_enabled", True) if settings else True

    def handle(self, tool_name: str, tool_input: dict) -> str:
        """Dispatch tool call and return JSON string result."""
        try:
            handlers = {
                "search_knowledge": self._search_knowledge,
                "get_jira_issue": self._get_jira_issue,
                "list_recent_activity": self._list_recent_activity,
                "get_document_content": self._get_document_content,
                "get_sprint_summary": self._get_sprint_summary,
                "search_by_person": self._search_by_person,
                "get_issues_with_deadlines": self._get_issues_with_deadlines,
                "get_project_stats": self._get_project_stats,
            }
            handler = handlers.get(tool_name)
            if not handler:
                return json.dumps({"error": f"Unknown tool: {tool_name}"})
            result = handler(tool_input)
            return json.dumps(result, ensure_ascii=False, default=str)
        except Exception as e:
            return json.dumps({"error": str(e), "tool": tool_name})

    def _search_knowledge(self, params: dict) -> dict:
        query = params.get("query", "")
        sources = params.get("sources") or None
        limit = min(int(params.get("limit", self._search_limit) or self._search_limit), 20)
        date_from = _iso_to_unix(params.get("date_from"))
        date_to = _iso_to_unix(params.get("date_to"))

        # --- Query expansion: generate variants for better recall ---
        queries = [query]
        if self._query_expansion_enabled and self.model and len(query) > 10:
            try:
                from brain.query_expander import expand_query
                queries = expand_query(query, self.model, max_variants=2)
            except Exception:
                queries = [query]

        # --- Multi-query retrieval: fetch candidates for each query variant ---
        seen_ids: set[str] = set()
        all_candidates: list[dict] = []

        for q in queries:
            results = self.chroma.query(
                query_text=q,
                sources=sources,
                limit=limit,
                date_from_unix=date_from,
                date_to_unix=date_to,
            )
            for r in results:
                # Deduplicate by document content hash
                doc_key = r.get("document", "")[:100]
                if doc_key not in seen_ids:
                    seen_ids.add(doc_key)
                    all_candidates.append(r)

        # --- Rerank candidates ---
        if self._reranker_enabled and len(all_candidates) > 1:
            try:
                from brain.reranker import rerank
                all_candidates = rerank(query, all_candidates, top_k=limit)
            except Exception:
                all_candidates = all_candidates[:limit]
        else:
            all_candidates = all_candidates[:limit]

        return {
            "results": [_format_result(r, self._content_max_chars) for r in all_candidates],
            "count": len(all_candidates),
            "query": query,
            "query_variants": queries if len(queries) > 1 else None,
        }

    def _get_jira_issue(self, params: dict) -> dict:
        issue_key = params.get("issue_key", "").upper()
        result = self.chroma.get_by_id(COLLECTION_JIRA, f"jira_{issue_key}")
        if not result:
            return {"error": f"Issue {issue_key} not found in knowledge base"}
        return {
            "issue_key": issue_key,
            "content": result["document"],
            "metadata": result["metadata"],
        }

    def _list_recent_activity(self, params: dict) -> dict:
        days = int(params.get("days_back") or params.get("days") or 7)
        sources = params.get("sources") or None
        limit = int(params.get("limit") or 20)

        cutoff = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())

        all_results: list[dict] = []

        # For Telegram: time-filtered by metadata
        tg_sources = [COLLECTION_TELEGRAM] if (not sources or COLLECTION_TELEGRAM in sources) else []
        for col_name in tg_sources:
            items = self.chroma.get_by_metadata(
                col_name,
                where={"timestamp": {"$gte": cutoff}},
                limit=limit,
            )
            for item in items:
                all_results.append({
                    "source": col_name,
                    "content": item["document"][:300],
                    "metadata": item["metadata"],
                    "timestamp": item["metadata"].get("timestamp", 0),
                })

        # For Jira: filter by updated
        jira_sources = [COLLECTION_JIRA] if (not sources or COLLECTION_JIRA in sources) else []
        for col_name in jira_sources:
            items = self.chroma.get_by_metadata(
                col_name,
                where={"updated": {"$gte": cutoff}},
                limit=limit,
            )
            for item in items:
                all_results.append({
                    "source": col_name,
                    "content": item["document"][:300],
                    "metadata": item["metadata"],
                    "timestamp": item["metadata"].get("updated", 0),
                })

        # For docs: filter by last_modified
        doc_sources = [COLLECTION_GDOCS] if (not sources or COLLECTION_GDOCS in sources) else []
        for col_name in doc_sources:
            items = self.chroma.get_by_metadata(
                col_name,
                where={"last_modified": {"$gte": cutoff}},
                limit=limit,
            )
            for item in items:
                all_results.append({
                    "source": col_name,
                    "content": item["document"][:300],
                    "metadata": item["metadata"],
                    "timestamp": item["metadata"].get("last_modified", 0),
                })

        # Sort by time descending
        all_results.sort(key=lambda x: x["timestamp"], reverse=True)
        return {
            "results": all_results[:limit],
            "count": len(all_results[:limit]),
            "days": days,
        }

    def _get_document_content(self, params: dict) -> dict:
        doc_id = params.get("doc_id", "").strip()
        doc_title = params.get("doc_title", "").strip()

        if doc_id:
            chunks = self.chroma.get_by_metadata(
                COLLECTION_GDOCS,
                where={"doc_id": {"$eq": doc_id}},
                limit=100,
            )
        elif doc_title:
            results = self.chroma.query(
                query_text=doc_title,
                sources=[COLLECTION_GDOCS],
                limit=10,
            )
            if not results:
                return {"error": f"No document found matching '{doc_title}'"}
            top_doc_id = results[0]["metadata"].get("doc_id", "")
            chunks = self.chroma.get_by_metadata(
                COLLECTION_GDOCS,
                where={"doc_id": {"$eq": top_doc_id}},
                limit=100,
            )
        else:
            return {"error": "Provide either doc_id or doc_title"}

        if not chunks:
            return {"error": "Document not found"}

        chunks.sort(key=lambda x: int(x["metadata"].get("chunk_index", 0)))
        full_text = "\n\n".join(c["document"] for c in chunks)
        meta = chunks[0]["metadata"]

        return {
            "doc_id": meta.get("doc_id"),
            "title": meta.get("doc_title"),
            "url": meta.get("url"),
            "owner": meta.get("owner"),
            "content": full_text[:8000],
            "chunk_count": len(chunks),
        }

    def _get_sprint_summary(self, params: dict) -> dict:
        sprint_name = params.get("sprint_name", "").lower()
        status_filter = [s.lower() for s in (params.get("status_filter") or [])]

        all_issues = self.chroma.get_by_metadata(COLLECTION_JIRA, where={}, limit=500)

        matching = [
            i for i in all_issues
            if sprint_name in i["metadata"].get("sprint_name", "").lower()
        ]

        if not matching:
            return {"error": f"No issues found for sprint matching '{sprint_name}'"}

        by_status: dict[str, list[dict]] = {}
        for issue in matching:
            status = issue["metadata"].get("status", "Unknown")
            if status_filter and status.lower() not in status_filter:
                continue
            by_status.setdefault(status, [])
            by_status[status].append({
                "key": issue["metadata"].get("issue_key"),
                "summary": issue["metadata"].get("summary"),
                "assignee": issue["metadata"].get("assignee"),
                "priority": issue["metadata"].get("priority"),
            })

        return {
            "sprint_name": sprint_name,
            "total_issues": len(matching),
            "by_status": by_status,
            "status_counts": {k: len(v) for k, v in by_status.items()},
        }

    def _search_by_person(self, params: dict) -> dict:
        person = params.get("person_name", "").lower()
        topic = params.get("topic", "")
        results: list[dict] = []

        tg_items = self.chroma.get_by_metadata(COLLECTION_TELEGRAM, where={}, limit=500)
        tg_from_person = [
            i for i in tg_items
            if person in i["metadata"].get("sender_name", "").lower()
        ]
        if topic:
            tg_search = self.chroma.query(
                query_text=f"{person} {topic}",
                sources=[COLLECTION_TELEGRAM],
                limit=10,
            )
            results.extend([_format_result(r, self._content_max_chars) for r in tg_search])
        else:
            for item in tg_from_person[:10]:
                results.append({
                    "source": COLLECTION_TELEGRAM,
                    "content": item["document"][:500],
                    "metadata": item["metadata"],
                })

        jira_items = self.chroma.get_by_metadata(COLLECTION_JIRA, where={}, limit=500)
        jira_assigned = [
            {
                "source": COLLECTION_JIRA,
                "content": item["document"][:500],
                "metadata": item["metadata"],
            }
            for item in jira_items
            if person in item["metadata"].get("assignee", "").lower()
            or person in item["metadata"].get("reporter", "").lower()
        ]
        results.extend(jira_assigned[:10])

        return {
            "person": person,
            "results": results[:20],
            "count": len(results[:20]),
        }

    def _get_issues_with_deadlines(self, params: dict) -> dict:
        status_filter = [s.lower() for s in (params.get("status_filter") or [])]
        overdue_only = bool(params.get("overdue_only", False))
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        all_issues = self.chroma.get_by_metadata(COLLECTION_JIRA, where={}, limit=1000)

        with_due = [
            i for i in all_issues
            if i["metadata"].get("due_date", "")
        ]

        if status_filter:
            with_due = [i for i in with_due if i["metadata"].get("status", "").lower() in status_filter]

        _completed = {"done", "resolved", "closed"}
        if overdue_only:
            with_due = [
                i for i in with_due
                if i["metadata"].get("due_date", "") < today
                and i["metadata"].get("status", "").lower() not in _completed
            ]

        with_due.sort(key=lambda i: i["metadata"].get("due_date", ""))

        return {
            "today": today,
            "total": len(with_due),
            "issues": [
                {
                    "key": i["metadata"].get("issue_key"),
                    "summary": i["metadata"].get("summary"),
                    "status": i["metadata"].get("status"),
                    "resolution": i["metadata"].get("resolution") or "",
                    "due_date": i["metadata"].get("due_date"),
                    "assignee": i["metadata"].get("assignee") or "Unassigned",
                    "priority": i["metadata"].get("priority"),
                    "sprint_name": i["metadata"].get("sprint_name") or "",
                    "story_points": i["metadata"].get("story_points") or 0,
                    "overdue": (
                        i["metadata"].get("due_date", "") < today
                        and i["metadata"].get("status", "").lower() not in _completed
                    ),
                }
                for i in with_due
            ],
        }

    def _get_project_stats(self, _params: dict) -> dict:
        chroma_stats = self.chroma.get_collection_stats()
        return {
            "knowledge_base": {
                "telegram_messages": chroma_stats.get(COLLECTION_TELEGRAM, 0),
                "jira_issues": chroma_stats.get(COLLECTION_JIRA, 0),
                "google_docs_chunks": chroma_stats.get(COLLECTION_GDOCS, 0),
                "unified_knowledge": chroma_stats.get(COLLECTION_UNIFIED, 0),
            }
        }
