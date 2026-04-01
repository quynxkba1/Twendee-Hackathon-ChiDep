"""Google Drive folder connector.

Recursively walks one or more Drive folders and ingests every supported file:
  - Google Docs        → chunked text (via Docs API)
  - Google Sheets      → row-per-document (via Sheets API)
  - PDF / plain text   → exported text, chunked

Tracks per-file modification time so only changed files are re-ingested.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

from arms.base_connector import BaseConnector
from arms.google_auth import get_google_credentials, parse_ids
from storage_layer.chroma_store import ChromaStore, COLLECTION_GDOCS
from storage_layer.sqlite_store import SQLiteStore

# MIME types
MIME_GDOC = "application/vnd.google-apps.document"
MIME_GSHEET = "application/vnd.google-apps.spreadsheet"
MIME_FOLDER = "application/vnd.google-apps.folder"
MIME_PDF = "application/pdf"
MIME_TEXT = "text/plain"

CHUNK_SIZE = 800
CHUNK_OVERLAP = 100

# Fields requested from Drive API for each file
FILE_FIELDS = "id,name,mimeType,modifiedTime,owners,webViewLink,size"
LIST_FIELDS = f"nextPageToken,files({FILE_FIELDS})"


class GoogleDriveFolderConnector(BaseConnector):
    SOURCE_TYPE = "google_drive_folder"

    def validate_config(self) -> None:
        if not self.credentials.get("credentials_file"):
            raise ValueError("credentials.credentials_file path required")
        if not self.settings.get("folder_ids"):
            raise ValueError("settings.folder_ids required (one or more Drive folder IDs)")

    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict[str, Any]:
        self.validate_config()

        creds_file = self.credentials["credentials_file"]
        token_file = self.credentials.get("token_file", "storage/google_token.json")
        creds = get_google_credentials(creds_file, token_file)

        from googleapiclient.discovery import build
        drive_svc = build("drive", "v3", credentials=creds)
        docs_svc = build("docs", "v1", credentials=creds)
        sheets_svc = build("sheets", "v4", credentials=creds)

        recursive = self.settings.get("recursive", True)
        file_types = self.settings.get("file_types", "all")  # all | docs | sheets | pdf

        folder_ids = parse_ids(self.settings["folder_ids"])
        results = {"synced": 0, "skipped": 0, "errors": 0, "files": []}

        for folder_id in folder_ids:
            self._walk_folder(
                folder_id=folder_id,
                drive_svc=drive_svc,
                docs_svc=docs_svc,
                sheets_svc=sheets_svc,
                recursive=recursive,
                file_types=file_types,
                project_id=project_id,
                chroma=chroma,
                sqlite=sqlite,
                results=results,
                depth=0,
            )

        sqlite.update_source_sync_status(
            project_id, self.SOURCE_TYPE,
            "ok" if results["errors"] == 0 else "partial",
        )
        return results

    # ── Internal ──────────────────────────────────────────────────────────────

    def _walk_folder(
        self,
        folder_id: str,
        drive_svc: Any,
        docs_svc: Any,
        sheets_svc: Any,
        recursive: bool,
        file_types: str,
        project_id: int,
        chroma: ChromaStore,
        sqlite: SQLiteStore,
        results: dict,
        depth: int,
    ) -> None:
        """List files in this folder, dispatch to ingestion helpers, recurse into subfolders."""
        if depth > 10:  # Safety cap on recursion
            return

        page_token = None
        while True:
            kwargs: dict = {
                "q": f"'{folder_id}' in parents and trashed = false",
                "fields": LIST_FIELDS,
                "pageSize": 100,
                "orderBy": "name",
            }
            if page_token:
                kwargs["pageToken"] = page_token

            try:
                resp = drive_svc.files().list(**kwargs).execute()
            except Exception as e:
                results["errors"] += 1
                break

            for f in resp.get("files", []):
                mime = f["mimeType"]
                if mime == MIME_FOLDER:
                    if recursive:
                        self._walk_folder(
                            folder_id=f["id"],
                            drive_svc=drive_svc,
                            docs_svc=docs_svc,
                            sheets_svc=sheets_svc,
                            recursive=recursive,
                            file_types=file_types,
                            project_id=project_id,
                            chroma=chroma,
                            sqlite=sqlite,
                            results=results,
                            depth=depth + 1,
                        )
                elif self._should_ingest(mime, file_types):
                    self._ingest_file(
                        file_meta=f,
                        drive_svc=drive_svc,
                        docs_svc=docs_svc,
                        sheets_svc=sheets_svc,
                        project_id=project_id,
                        chroma=chroma,
                        sqlite=sqlite,
                        results=results,
                    )

            page_token = resp.get("nextPageToken")
            if not page_token:
                break

    def _should_ingest(self, mime: str, file_types: str) -> bool:
        if file_types == "docs":
            return mime == MIME_GDOC
        if file_types == "sheets":
            return mime == MIME_GSHEET
        if file_types == "pdf":
            return mime == MIME_PDF
        # "all"
        return mime in (MIME_GDOC, MIME_GSHEET, MIME_PDF, MIME_TEXT)

    def _ingest_file(
        self,
        file_meta: dict,
        drive_svc: Any,
        docs_svc: Any,
        sheets_svc: Any,
        project_id: int,
        chroma: ChromaStore,
        sqlite: SQLiteStore,
        results: dict,
    ) -> None:
        file_id = file_meta["id"]
        mime = file_meta["mimeType"]
        name = file_meta.get("name", file_id)
        modified_ts = _parse_ts(file_meta.get("modifiedTime"))
        url = file_meta.get("webViewLink", f"https://drive.google.com/file/d/{file_id}")
        owners = file_meta.get("owners", [{}])
        owner = owners[0].get("displayName", "") if owners else ""

        # Skip if already ingested and not modified since
        source_key = f"drive_{file_id}"
        state = sqlite.get_sync_state(source_key, project_id)
        last_cursor = state.get("last_cursor")  # stores last modified ts as str
        if last_cursor and last_cursor == str(modified_ts):
            results["skipped"] += 1
            return

        try:
            if mime == MIME_GDOC:
                self._ingest_gdoc(file_id, name, modified_ts, owner, url, docs_svc, chroma, sqlite, project_id)
            elif mime == MIME_GSHEET:
                self._ingest_gsheet(file_id, name, modified_ts, owner, url, sheets_svc, chroma, sqlite, project_id)
            elif mime in (MIME_PDF, MIME_TEXT):
                self._ingest_exportable(file_id, name, mime, modified_ts, owner, url, drive_svc, chroma, sqlite, project_id)

            # Record last-modified cursor so we skip on future syncs unless file changes
            sqlite.set_sync_state(source_key, last_cursor=str(modified_ts), project_id=project_id)
            results["synced"] += 1
            results["files"].append({"name": name, "type": mime, "id": file_id})

        except Exception as e:
            results["errors"] += 1
            sqlite.log_ingestion("google_drive", source_key, status="error", error_msg=str(e), project_id=project_id)

    def _ingest_gdoc(
        self, doc_id, title, modified_ts, owner, url,
        docs_svc, chroma, sqlite, project_id,
    ) -> None:
        from arms.google_docs.loader import _extract_text_and_headings, _chunk_paragraphs
        doc = docs_svc.documents().get(documentId=doc_id).execute()
        actual_title = doc.get("title") or title
        paragraphs = _extract_text_and_headings(doc)
        chunks = _chunk_paragraphs(paragraphs)
        if not chunks:
            return
        chroma.upsert_gdoc_chunks(
            doc_id=doc_id, doc_title=actual_title, chunks=chunks,
            last_modified=modified_ts, owner=owner, url=url,
        )
        sqlite.log_ingestion("google_drive", f"doc_{doc_id}", chunk_count=len(chunks), project_id=project_id)

    def _ingest_gsheet(
        self, spreadsheet_id, title, modified_ts, owner, url,
        sheets_svc, chroma, sqlite, project_id,
    ) -> None:
        meta = sheets_svc.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
        actual_title = meta.get("properties", {}).get("title") or title
        total_chunks = 0

        for sheet in meta.get("sheets", []):
            sheet_title = sheet["properties"]["title"]
            range_name = f"'{sheet_title}'"
            result = (
                sheets_svc.spreadsheets()
                .values()
                .get(spreadsheetId=spreadsheet_id, range=range_name)
                .execute()
            )
            rows = result.get("values", [])
            if len(rows) < 2:
                continue  # No data rows

            headers = [str(h).strip() for h in rows[0]]
            chunks: list[tuple[str, str | None]] = []
            for i, row in enumerate(rows[1:], start=2):
                parts = []
                for j, val in enumerate(row):
                    header = headers[j] if j < len(headers) else f"col_{j}"
                    if val:
                        parts.append(f"{header}: {val}")
                if parts:
                    chunks.append(("\n".join(parts), sheet_title))

            if chunks:
                chroma.upsert_gdoc_chunks(
                    doc_id=f"sheet_{spreadsheet_id}_{sheet_title}",
                    doc_title=f"{actual_title} › {sheet_title}",
                    chunks=chunks,
                    last_modified=modified_ts,
                    owner=owner,
                    url=url,
                )
                total_chunks += len(chunks)

        if total_chunks:
            sqlite.log_ingestion("google_drive", f"sheet_{spreadsheet_id}", chunk_count=total_chunks, project_id=project_id)

    def _ingest_exportable(
        self, file_id, title, mime, modified_ts, owner, url,
        drive_svc, chroma, sqlite, project_id,
    ) -> None:
        """Export PDF or plain text file as text and ingest as chunks."""
        export_mime = "text/plain"
        try:
            if mime == MIME_PDF:
                # Drive can export PDFs as plain text
                content = drive_svc.files().export(fileId=file_id, mimeType=export_mime).execute()
            else:
                content = drive_svc.files().get_media(fileId=file_id).execute()

            if isinstance(content, bytes):
                text = content.decode("utf-8", errors="replace")
            else:
                text = str(content)
        except Exception:
            # Fallback: try get_media
            try:
                content = drive_svc.files().get_media(fileId=file_id).execute()
                text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else str(content)
            except Exception:
                raise

        if not text.strip():
            return

        chunks = _chunk_text(text, CHUNK_SIZE, CHUNK_OVERLAP)
        chroma.upsert_gdoc_chunks(
            doc_id=f"file_{file_id}",
            doc_title=title,
            chunks=chunks,
            last_modified=modified_ts,
            owner=owner,
            url=url,
        )
        sqlite.log_ingestion("google_drive", f"file_{file_id}", chunk_count=len(chunks), project_id=project_id)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_ts(dt_str: str | None) -> int:
    if not dt_str:
        return 0
    try:
        return int(datetime.fromisoformat(dt_str.replace("Z", "+00:00")).timestamp())
    except Exception:
        return 0


def _chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[tuple[str, None]]:
    """Split plain text into overlapping chunks."""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append((text[start:end].strip(), None))
        start = end - overlap
    return [(t, h) for t, h in chunks if t]
