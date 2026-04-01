"""Project Brain — multi-provider AI agent using LiteLLM.

Supports: Anthropic Claude, OpenAI GPT, Google Gemini.
Switch provider via AI_PROVIDER + BRAIN_MODEL in .env.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

import litellm

from brain.prompts import build_system_prompt
from brain.tools import TOOL_DEFINITIONS, ToolHandler
from config.settings import get_settings
from storage_layer.chroma_store import ChromaStore

# Suppress litellm verbose logging
litellm.set_verbose = False
import logging as _logging
_logging.getLogger("LiteLLM").setLevel(_logging.WARNING)
_logging.getLogger("litellm").setLevel(_logging.WARNING)

_RETRY_DELAYS = [5, 15, 30]  # seconds to wait on rate limit, per attempt


class ProjectBrain:
    def __init__(self, chroma: ChromaStore):
        settings = get_settings()
        self.model = self._resolve_model(settings)
        self.system_prompt = build_system_prompt(settings.project_name)
        self.tool_handler = ToolHandler(chroma, model=self.model, settings=settings)
        self.history_turns = settings.conversation_history_turns
        self._max_tokens = getattr(settings, "max_tokens", 4096)
        self._max_tool_iterations = getattr(settings, "max_tool_iterations", 8)

        # Set API keys for LiteLLM via environment variables (its preferred method)
        if settings.anthropic_api_key:
            os.environ["ANTHROPIC_API_KEY"] = settings.anthropic_api_key
        if settings.openai_api_key:
            os.environ["OPENAI_API_KEY"] = settings.openai_api_key
        if settings.gemini_api_key:
            os.environ["GEMINI_API_KEY"] = settings.gemini_api_key
        if settings.groq_api_key:
            os.environ["GROQ_API_KEY"] = settings.groq_api_key

    def _resolve_model(self, settings) -> str:
        """Return the correct LiteLLM model string based on provider."""
        provider = settings.ai_provider.lower()
        model = settings.brain_model

        # If model already has a provider prefix, use as-is
        if "/" in model:
            return model

        # Add provider prefix for Gemini (required by LiteLLM)
        if provider == "gemini" and not model.startswith("gemini/"):
            return f"gemini/{model}"

        return model

    def answer(
        self,
        user_message: str,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> str:
        history = conversation_history or []
        trimmed = self._trim_history(history)

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self.system_prompt},
            *trimmed,
            {"role": "user", "content": user_message},
        ]

        tool_used = False

        for iteration in range(self._max_tool_iterations):
            response = self._call_with_retry(messages)

            choice = response.choices[0]
            finish_reason = choice.finish_reason
            message = choice.message

            # Model returned answer without calling any tools on first turn — nudge it
            if iteration == 0 and not message.tool_calls and not tool_used:
                messages.append({
                    "role": "assistant",
                    "content": message.content or "",
                })
                messages.append({
                    "role": "user",
                    "content": (
                        "You answered without searching the knowledge base. "
                        "Please use search_knowledge or another tool to look up real data first, "
                        "then give your answer based only on what the tools return."
                    ),
                })
                continue

            # No tool calls — final answer
            if finish_reason == "stop" or not message.tool_calls:
                return message.content or ""

            # Tool calls — execute and continue loop
            tool_used = True
            messages.append({
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in message.tool_calls
                ],
            })

            for tc in message.tool_calls:
                try:
                    args = json.loads(tc.function.arguments)
                except json.JSONDecodeError:
                    args = {}
                result = self.tool_handler.handle(tc.function.name, args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result,
                })

        return "I exhausted my search iterations. Please try rephrasing your question."

    def _call_with_retry(self, messages: list[dict]) -> Any:
        """Call LiteLLM with automatic retry on rate limit errors."""
        for attempt, delay in enumerate([0] + _RETRY_DELAYS):
            if delay:
                time.sleep(delay)
            try:
                return litellm.completion(
                    model=self.model,
                    messages=messages,
                    tools=TOOL_DEFINITIONS,
                    tool_choice="auto",
                    max_tokens=self._max_tokens,
                )
            except litellm.RateLimitError:
                if attempt == len(_RETRY_DELAYS):
                    raise
        raise RuntimeError("Unreachable")

    def _trim_history(self, history: list[dict[str, str]]) -> list[dict[str, str]]:
        MAX_CHARS = 15_000
        total = 0
        trimmed = []
        for turn in reversed(history):
            content = turn.get("content") or ""
            turn_size = len(content) if isinstance(content, str) else 0
            if total + turn_size > MAX_CHARS:
                break
            trimmed.insert(0, turn)
            total += turn_size
        return trimmed[-self.history_turns:]
