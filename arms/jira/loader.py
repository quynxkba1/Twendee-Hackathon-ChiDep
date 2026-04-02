"""Jira data loader — full sync and incremental sync (Jira REST API v3)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


def _parse_jira_dt(dt_str: str | None) -> int:
    if not dt_str:
        return 0
    try:
        dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        return int(dt.timestamp())
    except Exception:
        return 0


def _extract_adf_text(node) -> str:
    """Recursively extract plain text from Atlassian Document Format (API v3)."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        parts = [_extract_adf_text(child) for child in node.get("content", [])]
        return " ".join(p for p in parts if p)
    return ""


def _get_sprint_info(fields: dict) -> tuple[str | None, str | None]:
    """Extract sprint name and id from customfield_10020."""
    try:
        sprints = fields.get("customfield_10020")
        if sprints and isinstance(sprints, list):
            sprint = sprints[-1]
            if isinstance(sprint, dict):
                return sprint.get("name"), str(sprint.get("id", ""))
    except Exception:
        pass
    return None, None


def _build_jira_url(server_url: str, issue_key: str) -> str:
    return f"{server_url.rstrip('/')}/browse/{issue_key}"


def sync_jira(
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    server_url: str,
    username: str,
    api_token: str,
    project_keys: list[str],
    incremental: bool = True,
) -> dict[str, Any]:
    """Sync Jira issues to ChromaDB using REST API v3."""
    auth = HTTPBasicAuth(username, api_token)
    base_url = server_url.rstrip("/")
    headers = {"Accept": "application/json", "Content-Type": "application/json"}

    state = sqlite.get_sync_state("jira")
    last_sync = state.get("last_sync_at")

    total_ingested = 0
    total_skipped = 0

    fields = [
        "summary", "description", "status", "issuetype", "priority",
        "assignee", "reporter", "created", "updated", "labels",
        "comment", "customfield_10020",  # sprint
        "duedate", "story_points", "customfield_10016",  # story points (next-gen)
        "customfield_10014",  # epic link (classic)
        "parent",             # epic / parent (next-gen)
        "resolution",
    ]

    search_url = f"{base_url}/rest/api/3/search/jql"

    for project_key in project_keys:
        print(f"  Syncing Jira project: {project_key}")

        jql_parts = [f"project = {project_key}"]
        if incremental and last_sync:
            dt = datetime.fromisoformat(last_sync.replace("Z", "+00:00"))
            jql_date = dt.strftime("%Y-%m-%d %H:%M")
            jql_parts.append(f'updated >= "{jql_date}"')
        jql = " AND ".join(jql_parts) + " ORDER BY updated ASC"

        next_page_token = None
        page_size = 100

        while True:
            payload: dict = {"jql": jql, "maxResults": page_size, "fields": fields}
            if next_page_token:
                payload["nextPageToken"] = next_page_token

            try:
                resp = requests.post(search_url, json=payload, auth=auth, headers=headers, timeout=30)
                if not resp.ok:
                    print(f"    Jira API error {resp.status_code}: {resp.text[:300]}")
                    return {"ingested": total_ingested, "skipped": total_skipped, "error": f"{resp.status_code}: {resp.text[:200]}"}
                data = resp.json()
            except Exception as e:
                print(f"    Error fetching Jira issues: {e}")
                return {"ingested": total_ingested, "skipped": total_skipped, "error": str(e)}

            issues = data.get("issues", [])
            if not issues:
                break

            for issue in issues:
                issue_key = issue["key"]
                f = issue.get("fields", {})

                description = _extract_adf_text(f.get("description"))

                comments = []
                try:
                    for c in f.get("comment", {}).get("comments", []):
                        author = c.get("author", {}).get("displayName", "Unknown")
                        body = _extract_adf_text(c.get("body"))
                        if body:
                            comments.append(f"{author}: {body}")
                except Exception:
                    pass

                sprint_name, sprint_id = _get_sprint_info(f)
                assignee = f["assignee"].get("displayName") if f.get("assignee") else None
                reporter = f["reporter"].get("displayName", "Unknown") if f.get("reporter") else "Unknown"

                # Story points: try next-gen field first, then classic
                story_points = f.get("customfield_10016") or f.get("story_points")
                try:
                    story_points = float(story_points) if story_points is not None else None
                except (TypeError, ValueError):
                    story_points = None

                # Epic: next-gen uses parent, classic uses customfield_10014
                epic_key, epic_name = None, None
                parent = f.get("parent")
                if parent and parent.get("fields", {}).get("issuetype", {}).get("name") == "Epic":
                    epic_key = parent.get("key")
                    epic_name = parent.get("fields", {}).get("summary")
                elif f.get("customfield_10014"):
                    epic_key = f.get("customfield_10014")

                resolution = f.get("resolution", {}).get("name") if f.get("resolution") else None

                chroma.upsert_jira_issue(
                    issue_key=issue_key,
                    issue_id=issue["id"],
                    summary=f.get("summary") or "",
                    description=description,
                    comments=comments,
                    status=f.get("status", {}).get("name", "Unknown"),
                    issue_type=f.get("issuetype", {}).get("name", "Unknown"),
                    priority=f.get("priority", {}).get("name", "Unknown"),
                    assignee=assignee,
                    reporter=reporter,
                    created=_parse_jira_dt(f.get("created")),
                    updated=_parse_jira_dt(f.get("updated")),
                    sprint_name=sprint_name,
                    sprint_id=sprint_id,
                    labels=list(f.get("labels") or []),
                    project_key=project_key,
                    url=_build_jira_url(base_url, issue_key),
                    due_date=f.get("duedate"),
                    story_points=story_points,
                    epic_key=epic_key,
                    epic_name=epic_name,
                    resolution=resolution,
                )
                sqlite.log_ingestion("jira", issue_key)
                total_ingested += 1

            next_page_token = data.get("nextPageToken")
            print(f"    Fetched {total_ingested} issues so far...")
            if not next_page_token or len(issues) < page_size:
                break

    sqlite.set_sync_state("jira")
    print(f"  Jira sync complete: {total_ingested} issues ingested")
    return {"ingested": total_ingested, "skipped": total_skipped}


class JiraConnector:
    SOURCE_TYPE = "jira"

    def __init__(self, credentials: dict, settings: dict):
        self.credentials = credentials
        self.settings = settings

    def validate_config(self) -> None:
        for key in ("server_url", "username", "api_token"):
            if not self.credentials.get(key):
                raise ValueError(f"credentials.{key} is required")
        if not self.settings.get("project_keys"):
            raise ValueError("settings.project_keys is required")

    def sync(self, project_id: int, chroma, sqlite) -> dict:
        self.validate_config()
        keys_raw = self.settings["project_keys"]
        if isinstance(keys_raw, list):
            project_keys = [k.strip() for k in keys_raw if k.strip()]
        else:
            # Handle JSON-encoded array e.g. '["SHIR"]'
            import json as _json
            try:
                parsed = _json.loads(keys_raw)
                if isinstance(parsed, list):
                    project_keys = [k.strip() for k in parsed if k.strip()]
                else:
                    project_keys = [str(parsed).strip()]
            except (ValueError, TypeError):
                project_keys = [k.strip() for k in keys_raw.replace(",", "\n").splitlines() if k.strip()]
        result = sync_jira(
            chroma=chroma,
            sqlite=sqlite,
            server_url=self.credentials["server_url"],
            username=self.credentials["username"],
            api_token=self.credentials["api_token"],
            project_keys=project_keys,
            incremental=self.settings.get("incremental", False),
        )
        sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
        return result
