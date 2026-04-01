"""Connector registry — maps source_type string to connector class."""
from __future__ import annotations

from arms.base_connector import BaseConnector


def get_connector(source_type: str, credentials: dict, settings: dict) -> BaseConnector:
    """Instantiate the right connector for source_type."""
    if source_type == "jira":
        from arms.jira.loader import JiraConnector
        return JiraConnector(credentials, settings)
    if source_type == "slack":
        from arms.slack.loader import SlackConnector
        return SlackConnector(credentials, settings)
    if source_type == "google_docs":
        from arms.google_docs.loader import GoogleDocsConnector
        return GoogleDocsConnector(credentials, settings)
    if source_type == "google_sheets":
        from arms.google_sheets.loader import GoogleSheetsConnector
        return GoogleSheetsConnector(credentials, settings)
    if source_type == "google_drive_folder":
        from arms.google_drive.loader import GoogleDriveFolderConnector
        return GoogleDriveFolderConnector(credentials, settings)
    if source_type == "telegram":
        from arms.telegram.loader import TelegramConnector
        return TelegramConnector(credentials, settings)
    raise ValueError(f"Unknown source type: {source_type!r}")


# ── UI field descriptors ───────────────────────────────────────────────────────
# type: "text" (default) | "password" | "textarea" | "select" | "checkbox"
# For "textarea": value is newline- or comma-separated IDs/names.
# For "select": provide "options": [{"value": ..., "label": ...}]

SUPPORTED_SOURCES = [
    {
        "type": "jira",
        "label": "Jira",
        "icon": "🔵",
        "description": "Issues, sprints, and comments",
        "guide": {
            "title": "How to get your Jira API token",
            "url": "https://id.atlassian.com/manage-profile/security/api-tokens",
            "steps": [
                "Go to id.atlassian.com → Security → API tokens",
                "Click Create API token, give it a name, copy the value",
                "Server URL is your Atlassian domain: https://yourcompany.atlassian.net",
                "Project Keys are shown in the Jira URL: /projects/KEY/...",
            ],
        },
        "credential_fields": [
            {"key": "server_url", "label": "Server URL", "placeholder": "https://your-org.atlassian.net"},
            {"key": "username", "label": "Username / Email", "placeholder": "you@example.com"},
            {"key": "api_token", "label": "API Token", "type": "password", "placeholder": "••••••••"},
        ],
        "setting_fields": [
            {"key": "project_keys", "label": "Project Keys", "placeholder": "PROJ\nBACKEND\nMOBILE",
             "type": "textarea", "hint": "One per line, or comma-separated"},
        ],
    },
    {
        "type": "slack",
        "label": "Slack",
        "icon": "💬",
        "description": "Channel messages and threads",
        "guide": {
            "title": "How to create a Slack Bot Token",
            "url": "https://api.slack.com/apps",
            "steps": [
                "Go to api.slack.com/apps → Create New App → From scratch",
                "Under OAuth & Permissions → add Bot Token Scopes: channels:history, channels:read, users:read",
                "Click Install to Workspace, then copy the Bot User OAuth Token (xoxb-...)",
                "Use channel names without # e.g. general, dev-team",
            ],
        },
        "credential_fields": [
            {"key": "bot_token", "label": "Bot Token", "placeholder": "xoxb-...", "type": "password"},
        ],
        "setting_fields": [
            {"key": "channel_names", "label": "Channel Names", "placeholder": "general\ndev-team\ndesign",
             "type": "textarea", "hint": "One per line, or comma-separated"},
            {"key": "days_back", "label": "Days of history to fetch", "placeholder": "90"},
        ],
    },
    {
        "type": "google_docs",
        "label": "Google Docs",
        "icon": "📄",
        "description": "Documents and wikis",
        "guide": {
            "title": "How to set up Google OAuth credentials",
            "url": "https://console.cloud.google.com/apis/credentials",
            "steps": [
                "Go to console.cloud.google.com → create or select a project",
                "Enable APIs: search and enable Google Docs API + Google Drive API",
                "Credentials → Create Credentials → OAuth 2.0 Client ID → Desktop app",
                "Download JSON and save it as credentials.json next to this project",
                "First sync opens a browser tab to authorize — token is then saved automatically",
            ],
        },
        "credential_fields": [
            {"key": "credentials_file", "label": "OAuth Credentials JSON path", "placeholder": "credentials.json"},
        ],
        "setting_fields": [
            {"key": "doc_ids", "label": "Document IDs", "type": "textarea",
             "placeholder": "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms\n2CyjiNWt1YSB6OLELwcmCaahnVurqumctu85PhWF3vnt",
             "hint": "Copy the ID from the Doc URL: docs.google.com/document/d/{ID}/edit"},
        ],
    },
    {
        "type": "google_sheets",
        "label": "Google Sheets",
        "icon": "📊",
        "description": "Spreadsheet rows as knowledge",
        "guide": {
            "title": "How to set up Google OAuth credentials",
            "url": "https://console.cloud.google.com/apis/credentials",
            "steps": [
                "Go to console.cloud.google.com → create or select a project",
                "Enable APIs: search and enable Google Sheets API + Google Drive API",
                "Credentials → Create Credentials → OAuth 2.0 Client ID → Desktop app",
                "Download JSON and save it as credentials.json next to this project",
                "First sync opens a browser tab to authorize — token is then saved automatically",
            ],
        },
        "credential_fields": [
            {"key": "credentials_file", "label": "OAuth Credentials JSON path", "placeholder": "credentials.json"},
        ],
        "setting_fields": [
            {"key": "spreadsheet_ids", "label": "Spreadsheet IDs", "type": "textarea",
             "placeholder": "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms\n2CyjiNWt1YSB6OLELwcmCaahnVurqumctu85PhWF3vnt",
             "hint": "Copy the ID from the Sheet URL: docs.google.com/spreadsheets/d/{ID}/edit"},
        ],
    },
    {
        "type": "google_drive_folder",
        "label": "Google Drive Folder",
        "icon": "📁",
        "description": "Entire folders: Docs, Sheets & PDFs",
        "guide": {
            "title": "How to set up Google OAuth credentials",
            "url": "https://console.cloud.google.com/apis/credentials",
            "steps": [
                "Go to console.cloud.google.com → create or select a project",
                "Enable APIs: Google Docs API, Google Sheets API, Google Drive API",
                "Credentials → Create Credentials → OAuth 2.0 Client ID → Desktop app",
                "Download JSON and save as credentials.json — same file works for Docs/Sheets too",
                "Folder ID is in the URL: drive.google.com/drive/folders/{ID}",
            ],
        },
        "credential_fields": [
            {"key": "credentials_file", "label": "OAuth Credentials JSON path", "placeholder": "credentials.json"},
        ],
        "setting_fields": [
            {"key": "folder_ids", "label": "Folder IDs", "type": "textarea",
             "placeholder": "1A2B3C4D5E6F7G8H9I0J\n2B3C4D5E6F7G8H9I0J1K",
             "hint": "Copy from the folder URL: drive.google.com/drive/folders/{ID}"},
            {"key": "recursive", "label": "Include subfolders", "type": "select",
             "options": [{"value": "true", "label": "Yes — walk all subfolders"}, {"value": "false", "label": "No — top level only"}]},
            {"key": "file_types", "label": "File types to import", "type": "select",
             "options": [
                 {"value": "all", "label": "All (Docs, Sheets, PDFs, Text)"},
                 {"value": "docs", "label": "Google Docs only"},
                 {"value": "sheets", "label": "Google Sheets only"},
                 {"value": "pdf", "label": "PDFs only"},
             ]},
        ],
    },
    {
        "type": "telegram",
        "label": "Telegram",
        "icon": "✈️",
        "description": "Full group history via MTProto + real-time bot monitoring",
        "guide": {
            "title": "How to fetch full Telegram group history",
            "url": "https://my.telegram.org",
            "steps": [
                "Option A — Full history (MTProto): go to my.telegram.org → Log in → API development tools → create an app → copy API ID and API Hash",
                "Enter API ID, API Hash, Bot Token, and Chat IDs below → Save",
                "First time only: run  python3 -m scripts.ingest_telegram_api  in your terminal to log in with your phone number + OTP. After that, Sync All works from the UI automatically.",
                "Option B — Bot only (real-time): create a bot via @BotFather, add to group, enter Bot Token + Chat IDs. No history will be fetched.",
                "Get Chat ID: add @userinfobot to the group — it replies with the ID (e.g. -5219269277)",
            ],
        },
        "credential_fields": [
            {"key": "api_id", "label": "API ID", "placeholder": "12345678",
             "hint": "From my.telegram.org → API development tools"},
            {"key": "api_hash", "label": "API Hash", "type": "password", "placeholder": "0123456789abcdef...",
             "hint": "From my.telegram.org → API development tools"},
            {"key": "bot_token", "label": "Bot Token (optional)", "placeholder": "123456:ABC-DEF...", "type": "password",
             "hint": "From @BotFather — required only for real-time bot responses"},
        ],
        "setting_fields": [
            {"key": "chat_ids", "label": "Group / Chat IDs", "type": "textarea",
             "placeholder": "-5219269277\n-1001234567890",
             "hint": "One per line — add @userinfobot to the group to get its ID"},
            {"key": "limit", "label": "Message limit per chat (0 = all)", "placeholder": "0",
             "hint": "Leave 0 to fetch the full history"},
        ],
    },
]
