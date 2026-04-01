"""
Knowledge Synthesizer — creates unified documents combining Jira issues
with related Telegram discussions for richer RAG context.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from storage_layer.chroma_store import (
    ChromaStore,
    COLLECTION_JIRA,
    COLLECTION_TELEGRAM,
    COLLECTION_UNIFIED,
)
from storage_layer.sqlite_store import SQLiteStore

logger = logging.getLogger(__name__)


def synthesize_unified_knowledge(
    chroma: ChromaStore,
    sqlite: SQLiteStore | None = None,
    max_telegram_per_issue: int = 5,
    min_relevance: float = 0.4,
) -> dict:
    """
    For each Jira issue, find related Telegram messages and create
    a unified document in the unified_knowledge collection.

    Returns: {"unified_documents": N, "skipped": M}
    """
    jira_issues = chroma.get_by_metadata(COLLECTION_JIRA, where={}, limit=1000)
    if not jira_issues:
        logger.info("No Jira issues found — skipping synthesis.")
        return {"unified_documents": 0, "skipped": 0}

    unified_count = 0
    skipped = 0

    for issue in jira_issues:
        issue_key = issue["metadata"].get("issue_key", "")
        if not issue_key:
            skipped += 1
            continue

        summary = issue["metadata"].get("summary", "")
        status = issue["metadata"].get("status", "")
        assignee = issue["metadata"].get("assignee", "")

        # Search for related Telegram messages using issue key + summary
        search_query = f"{issue_key} {summary}"
        tg_results = chroma.query(
            query_text=search_query,
            sources=[COLLECTION_TELEGRAM],
            limit=max_telegram_per_issue,
        )

        # Filter by minimum relevance (distance < threshold means more relevant)
        relevant_tg = [
            r for r in tg_results
            if (1 - r.get("distance", 1)) >= min_relevance
        ]

        if not relevant_tg:
            # Still create a unified doc with just Jira content (richer metadata)
            unified_content = _build_jira_only_doc(issue)
        else:
            unified_content = _build_unified_doc(issue, relevant_tg)

        metadata = {
            "issue_key": issue_key,
            "summary": summary,
            "status": status,
            "assignee": assignee or "",
            "source_types": "jira,telegram" if relevant_tg else "jira",
            "telegram_count": len(relevant_tg),
            "updated": issue["metadata"].get("updated", 0),
            "project_key": issue["metadata"].get("project_key", ""),
        }

        chroma.upsert_unified_document(
            doc_id=f"unified_{issue_key}",
            content=unified_content,
            metadata=metadata,
        )
        unified_count += 1

    logger.info(f"Synthesis complete: {unified_count} unified docs created, {skipped} skipped.")
    return {"unified_documents": unified_count, "skipped": skipped}


def _build_jira_only_doc(issue: dict) -> str:
    meta = issue["metadata"]
    issue_key = meta.get("issue_key", "")
    summary = meta.get("summary", "")
    status = meta.get("status", "")
    assignee = meta.get("assignee", "Unknown")
    priority = meta.get("priority", "")
    sprint = meta.get("sprint_name", "")
    url = meta.get("url", "")

    lines = [
        f"# {issue_key}: {summary}",
        f"**Status**: {status}  |  **Priority**: {priority}  |  **Assignee**: {assignee}",
    ]
    if sprint:
        lines.append(f"**Sprint**: {sprint}")
    if url:
        lines.append(f"**URL**: {url}")
    lines.append("")
    lines.append(issue["document"])
    return "\n".join(lines)


def _build_unified_doc(issue: dict, tg_results: list[dict]) -> str:
    jira_section = _build_jira_only_doc(issue)

    tg_lines = ["## Related Telegram Discussions\n"]
    for r in tg_results:
        meta = r["metadata"]
        sender = meta.get("sender_name", "Unknown")
        date_str = meta.get("date_str", "")
        text = r["document"][:800]
        tg_lines.append(f"**{sender}** ({date_str[:10] if date_str else ''}):")
        tg_lines.append(text)
        tg_lines.append("")

    return jira_section + "\n\n" + "\n".join(tg_lines)
