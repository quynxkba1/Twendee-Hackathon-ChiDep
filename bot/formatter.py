"""Format brain responses for Telegram MarkdownV2."""
from __future__ import annotations

import re


def _escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    special = r"_*[]()~`>#+-=|{}.!"
    for char in special:
        text = text.replace(char, f"\\{char}")
    return text


def format_response(text: str) -> str:
    """
    Convert markdown-ish text from Claude to Telegram-safe HTML
    (we use HTML parse mode instead of MarkdownV2 for simplicity).
    """
    # We'll use HTML parse mode — simpler to escape than MarkdownV2
    lines = text.split("\n")
    result = []

    in_code_block = False
    code_buffer = []

    for line in lines:
        # Code blocks
        if line.strip().startswith("```"):
            if in_code_block:
                in_code_block = False
                code_content = "\n".join(code_buffer)
                result.append(f"<pre>{_escape_html(code_content)}</pre>")
                code_buffer = []
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_buffer.append(line)
            continue

        # Inline code
        line = re.sub(r"`([^`]+)`", lambda m: f"<code>{_escape_html(m.group(1))}</code>", line)

        # Bold **text**
        line = re.sub(r"\*\*(.+?)\*\*", lambda m: f"<b>{_escape_html(m.group(1))}</b>", line)

        # Bold *text*  (single asterisk)
        line = re.sub(r"\*(.+?)\*", lambda m: f"<b>{_escape_html(m.group(1))}</b>", line)

        # Bullet points
        if re.match(r"^[\s]*[-•]\s", line):
            line = "• " + line.lstrip("- •").lstrip()
        elif re.match(r"^[\s]*\d+\.\s", line):
            # Numbered list — keep as-is but escape
            pass
        else:
            # Regular line — escape HTML
            line = _escape_html(line)

        result.append(line)

    # Handle unclosed code block
    if in_code_block and code_buffer:
        result.append(f"<pre>{_escape_html(chr(10).join(code_buffer))}</pre>")

    formatted = "\n".join(result)

    # Telegram has a 4096 char limit per message
    if len(formatted) > 4000:
        formatted = formatted[:3900] + "\n\n<i>... (truncated)</i>"

    return formatted


def _escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def split_long_message(text: str, max_len: int = 4000) -> list[str]:
    """Split text into Telegram-safe chunks without breaking mid-word."""
    if len(text) <= max_len:
        return [text]

    chunks = []
    while text:
        if len(text) <= max_len:
            chunks.append(text)
            break
        # Find last newline before limit
        split_at = text.rfind("\n", 0, max_len)
        if split_at == -1:
            split_at = max_len
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip("\n")

    return chunks
