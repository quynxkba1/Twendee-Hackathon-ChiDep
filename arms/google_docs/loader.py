"""Google Docs loader — fetches and chunks documents for RAG."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from googleapiclient.discovery import build

from arms.google_auth import get_google_credentials, parse_ids
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore

CHUNK_SIZE = 800        # ~target characters per chunk
CHUNK_OVERLAP = 100     # characters overlap between chunks


def _get_credentials(credentials_file: str, token_file: str):
    """Thin wrapper kept for backward compatibility."""
    return get_google_credentials(credentials_file, token_file)


def _extract_text_and_headings(doc: dict) -> list[tuple[str, str | None]]:
    """
    Walk Google Doc body elements and extract paragraphs with their section heading.
    Returns list of (paragraph_text, current_heading).
    """
    paragraphs: list[tuple[str, str | None]] = []
    current_heading: str | None = None

    body = doc.get("body", {})
    for element in body.get("content", []):
        paragraph = element.get("paragraph")
        if not paragraph:
            continue

        style = paragraph.get("paragraphStyle", {}).get("namedStyleType", "")
        text_parts = []
        for pe in paragraph.get("elements", []):
            text_run = pe.get("textRun", {})
            text_parts.append(text_run.get("content", ""))
        text = "".join(text_parts).strip()

        if not text:
            continue

        if "HEADING" in style:
            current_heading = text
            # Include headings as their own paragraph too
            paragraphs.append((text, current_heading))
        else:
            paragraphs.append((text, current_heading))

    return paragraphs


def _chunk_paragraphs(
    paragraphs: list[tuple[str, str | None]],
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
) -> list[tuple[str, str | None]]:
    """Combine paragraphs into chunks with approximate size limit."""
    chunks: list[tuple[str, str | None]] = []
    current_text = ""
    current_heading: str | None = None

    for text, heading in paragraphs:
        if heading and heading != current_heading:
            # Flush current chunk on heading change
            if current_text.strip():
                chunks.append((current_text.strip(), current_heading))
                # Keep overlap
                current_text = current_text[-overlap:] if len(current_text) > overlap else current_text
            current_heading = heading

        current_text += "\n" + text

        if len(current_text) >= chunk_size:
            chunks.append((current_text.strip(), current_heading))
            current_text = current_text[-overlap:]  # Keep overlap for continuity

    if current_text.strip():
        chunks.append((current_text.strip(), current_heading))

    return chunks


def sync_google_docs(
    chroma: ChromaStore,
    sqlite: SQLiteStore,
    doc_ids: list[str],
    credentials_file: str,
    token_file: str,
) -> dict[str, Any]:
    """Fetch and index Google Docs."""
    if not doc_ids:
        print("  No Google Doc IDs configured, skipping.")
        return {"ingested": 0}

    try:
        creds = _get_credentials(credentials_file, token_file)
    except FileNotFoundError:
        print(f"  Google credentials file not found: {credentials_file}")
        print("  Download from Google Cloud Console > APIs > Credentials > OAuth 2.0")
        return {"ingested": 0, "error": "credentials_not_found"}

    docs_service = build("docs", "v1", credentials=creds)
    drive_service = build("drive", "v3", credentials=creds)

    total_ingested = 0

    for doc_id in doc_ids:
        doc_id = doc_id.strip()
        if not doc_id:
            continue
        try:
            print(f"  Fetching Google Doc: {doc_id}")
            doc = docs_service.documents().get(documentId=doc_id).execute()
            doc_title = doc.get("title", "Untitled")

            # Get last modified time and owner from Drive
            drive_meta = drive_service.files().get(
                fileId=doc_id,
                fields="modifiedTime,owners"
            ).execute()

            last_modified_str = drive_meta.get("modifiedTime", "")
            last_modified = 0
            if last_modified_str:
                dt = datetime.fromisoformat(last_modified_str.replace("Z", "+00:00"))
                last_modified = int(dt.timestamp())

            owners = drive_meta.get("owners", [])
            owner = owners[0].get("displayName", "Unknown") if owners else "Unknown"
            url = f"https://docs.google.com/document/d/{doc_id}/edit"

            paragraphs = _extract_text_and_headings(doc)
            chunks = _chunk_paragraphs(paragraphs)

            chroma.upsert_gdoc_chunks(
                doc_id=doc_id,
                doc_title=doc_title,
                chunks=chunks,
                last_modified=last_modified,
                owner=owner,
                url=url,
            )
            sqlite.log_ingestion("google_docs", doc_id, chunk_count=len(chunks))
            sqlite.set_sync_state("google_docs")
            print(f"    → '{doc_title}' ingested with {len(chunks)} chunks")
            total_ingested += 1

        except Exception as e:
            print(f"  Error processing doc {doc_id}: {e}")
            sqlite.log_ingestion("google_docs", doc_id, status="error", error_msg=str(e))

    return {"ingested": total_ingested}


class GoogleDocsConnector:
    SOURCE_TYPE = "google_docs"

    def __init__(self, credentials: dict, settings: dict):
        self.credentials = credentials
        self.settings = settings

    def validate_config(self) -> None:
        if not self.credentials.get("credentials_file"):
            raise ValueError("credentials.credentials_file path required")
        if not self.settings.get("doc_ids"):
            raise ValueError("settings.doc_ids (list or comma-separated string) required")

    def sync(self, project_id: int, chroma, sqlite) -> dict:
        self.validate_config()
        doc_ids = parse_ids(self.settings["doc_ids"])
        token_file = self.credentials.get("token_file", "storage/google_token.json")
        result = sync_google_docs(
            chroma=chroma,
            sqlite=sqlite,
            doc_ids=doc_ids,
            credentials_file=self.credentials["credentials_file"],
            token_file=token_file,
        )
        sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
        return result
