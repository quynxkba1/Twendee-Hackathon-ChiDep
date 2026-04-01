"""Conversation memory with rolling summary for long-term context retention."""
from __future__ import annotations

import logging
from typing import Any

import litellm

logger = logging.getLogger(__name__)

SUMMARY_THRESHOLD_TURNS = 10   # Summarize when history exceeds this many turns
SUMMARY_MAX_TOKENS = 300        # Max tokens for the summary


def summarize_history(turns: list[dict[str, str]], model: str) -> str:
    """
    Produce a concise summary of conversation turns using the LLM.
    Used when history is too long to pass in full.
    """
    if not turns:
        return ""
    try:
        history_text = "\n".join(
            f"{t['role'].upper()}: {t['content'][:300]}"
            for t in turns
        )
        prompt = (
            "Summarize the following conversation history concisely. "
            "Focus on: decisions made, issues discussed, action items, and key facts mentioned. "
            "Keep it under 200 words.\n\n"
            f"Conversation:\n{history_text}"
        )
        response = litellm.completion(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=SUMMARY_MAX_TOKENS,
            temperature=0.2,
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.warning(f"History summarization failed: {e}")
        return ""


class ConversationMemory:
    """
    Manages conversation history with automatic summarization of older turns.
    Keeps the most recent turns in full, older turns as a summary.
    """

    def __init__(self, model: str, recent_turns: int = 10, max_chars: int = 15_000):
        self.model = model
        self.recent_turns = recent_turns
        self.max_chars = max_chars
        self._summary: str = ""
        self._recent: list[dict[str, str]] = []

    def add(self, role: str, content: str) -> None:
        self._recent.append({"role": role, "content": content})

    def load_from_history(self, history: list[dict[str, str]]) -> None:
        """Load existing history, summarizing old turns if needed."""
        if len(history) <= self.recent_turns:
            self._recent = list(history)
            return

        old_turns = history[:-self.recent_turns]
        self._recent = list(history[-self.recent_turns:])

        if old_turns:
            self._summary = summarize_history(old_turns, self.model)

    def get_messages(self) -> list[dict[str, str]]:
        """Return messages to inject into the LLM context."""
        messages = []
        if self._summary:
            messages.append({
                "role": "user",
                "content": f"[Conversation summary so far]: {self._summary}",
            })
            messages.append({
                "role": "assistant",
                "content": "Understood. I have context from our earlier conversation.",
            })
        messages.extend(self._recent)
        return messages

    def trim_to_fit(self, history: list[dict[str, str]]) -> list[dict[str, str]]:
        """Trim history to fit within max_chars, keeping the most recent turns."""
        total = 0
        trimmed = []
        for turn in reversed(history):
            content = turn.get("content") or ""
            size = len(content) if isinstance(content, str) else 0
            if total + size > self.max_chars:
                break
            trimmed.insert(0, turn)
            total += size
        return trimmed
