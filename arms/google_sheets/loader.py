"""Google Sheets connector — ingests spreadsheet rows as documents."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from arms.base_connector import BaseConnector
from arms.google_auth import get_google_credentials, parse_ids
from storage_layer.chroma_store import ChromaStore
from storage_layer.sqlite_store import SQLiteStore


class GoogleSheetsConnector(BaseConnector):
    SOURCE_TYPE = "google_sheets"

    def validate_config(self) -> None:
        if not self.credentials.get("credentials_file"):
            raise ValueError("credentials.credentials_file path required")
        if not self.settings.get("spreadsheet_ids"):
            raise ValueError("settings.spreadsheet_ids required")

    def sync(self, project_id: int, chroma: ChromaStore, sqlite: SQLiteStore) -> dict[str, Any]:
        self.validate_config()

        from googleapiclient.discovery import build

        creds_file = self.credentials["credentials_file"]
        token_file = self.credentials.get("token_file", "storage/google_token.json")
        creds = get_google_credentials(creds_file, token_file)

        sheets_svc = build("sheets", "v4", credentials=creds)
        drive_svc = build("drive", "v3", credentials=creds)

        spreadsheet_ids = parse_ids(self.settings["spreadsheet_ids"])

        synced = skipped = 0
        for spreadsheet_id in spreadsheet_ids:
            s, sk = self._sync_spreadsheet(spreadsheet_id, sheets_svc, drive_svc, project_id, chroma, sqlite)
            synced += s
            skipped += sk

        sqlite.update_source_sync_status(project_id, self.SOURCE_TYPE, "ok")
        return {"synced": synced, "skipped": skipped}

    def _sync_spreadsheet(
        self,
        spreadsheet_id: str,
        sheets_svc: Any,
        drive_svc: Any,
        project_id: int,
        chroma: ChromaStore,
        sqlite: SQLiteStore,
    ) -> tuple[int, int]:
        meta = sheets_svc.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
        title = meta.get("properties", {}).get("title", spreadsheet_id)
        url = f"https://docs.google.com/spreadsheets/d/{spreadsheet_id}"

        try:
            drive_meta = drive_svc.files().get(
                fileId=spreadsheet_id, fields="modifiedTime,owners"
            ).execute()
            modified_ts = int(
                datetime.fromisoformat(
                    drive_meta["modifiedTime"].replace("Z", "+00:00")
                ).timestamp()
            )
            owners = drive_meta.get("owners", [{}])
            owner = owners[0].get("displayName", "") if owners else ""
        except Exception:
            modified_ts = int(datetime.now(timezone.utc).timestamp())
            owner = ""

        synced = skipped = 0
        for sheet in meta.get("sheets", []):
            sheet_title = sheet["properties"]["title"]
            result = (
                sheets_svc.spreadsheets()
                .values()
                .get(spreadsheetId=spreadsheet_id, range=f"'{sheet_title}'")
                .execute()
            )
            rows = result.get("values", [])
            if len(rows) < 2:
                continue

            headers = [str(h).strip() for h in rows[0]]
            chunks: list[tuple[str, str | None]] = []

            for row in rows[1:]:
                parts = []
                for j, val in enumerate(row):
                    header = headers[j] if j < len(headers) else f"col_{j}"
                    if val:
                        parts.append(f"{header}: {val}")
                if parts:
                    chunks.append(("\n".join(parts), sheet_title))

            source_id = f"{spreadsheet_id}_{sheet_title}"
            if sqlite.is_ingested("google_sheets", source_id, project_id):
                skipped += len(chunks)
                continue

            chroma.upsert_gdoc_chunks(
                doc_id=f"sheet_{spreadsheet_id}_{sheet_title}",
                doc_title=f"{title} › {sheet_title}",
                chunks=chunks,
                last_modified=modified_ts,
                owner=owner,
                url=url,
            )
            sqlite.log_ingestion("google_sheets", source_id, chunk_count=len(chunks), project_id=project_id)
            synced += len(chunks)

        return synced, skipped
