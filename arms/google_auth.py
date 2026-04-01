"""Shared Google OAuth helper for all Google connectors.

Uses a single broad token that covers Docs, Sheets, and Drive access.
Token is cached at `token_file` so the browser OAuth flow only runs once.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

# Full scopes needed across all Google connectors
GOOGLE_SCOPES = [
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
]


def get_google_credentials(credentials_file: str, token_file: str) -> Any:
    """
    Return valid Google OAuth2 credentials.

    - On first run: opens a browser for the OAuth consent flow, saves token.
    - On subsequent runs: loads the saved token and refreshes if expired.
    - `credentials_file`: path to the OAuth 2.0 Client JSON from Google Cloud Console.
    - `token_file`: where to persist the access/refresh token.
    """
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as e:
        raise RuntimeError(
            "Google auth libraries missing — run: pip install google-auth-oauthlib google-auth-httplib2"
        ) from e

    Path(token_file).parent.mkdir(parents=True, exist_ok=True)

    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, GOOGLE_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(credentials_file):
                raise FileNotFoundError(
                    f"Google credentials file not found: {credentials_file}\n"
                    "Download it from Google Cloud Console → APIs & Services → Credentials → OAuth 2.0 Client"
                )
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, GOOGLE_SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_file, "w") as f:
            f.write(creds.to_json())

    return creds


def parse_ids(raw: str | list) -> list[str]:
    """Accept comma-separated, newline-separated, or list input and return clean ID list."""
    if isinstance(raw, list):
        return [str(x).strip() for x in raw if str(x).strip()]
    # Handle both comma and newline as separators
    import re
    return [x.strip() for x in re.split(r"[,\n\r]+", str(raw)) if x.strip()]
