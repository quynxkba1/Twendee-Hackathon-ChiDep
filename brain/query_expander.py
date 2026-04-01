"""LLM-based query expansion for better retrieval recall."""
from __future__ import annotations

import json
import logging

import litellm

logger = logging.getLogger(__name__)


def expand_query(query: str, model: str, max_variants: int = 2) -> list[str]:
    """
    Use LLM to generate alternative search queries for better recall.
    Returns the original query plus up to max_variants alternatives.
    Always returns at least [query] even on failure.
    """
    try:
        prompt = (
            f"Generate {max_variants} alternative search queries for the following question "
            f"to help retrieve relevant information from a knowledge base (Jira issues, "
            f"Telegram messages, Google Docs).\n\n"
            f"Original question: {query}\n\n"
            f"Return ONLY a JSON array of strings with the alternative queries. "
            f"Make them more specific or use different keywords. "
            f"Example: [\"alternative query 1\", \"alternative query 2\"]"
        )
        response = litellm.completion(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=150,
            temperature=0.4,
        )
        content = response.choices[0].message.content.strip()
        # Extract JSON array
        start = content.find("[")
        end = content.rfind("]") + 1
        if start >= 0 and end > start:
            alternatives = json.loads(content[start:end])
            if isinstance(alternatives, list):
                unique = [q for q in alternatives if isinstance(q, str) and q.strip() and q != query]
                return [query] + unique[:max_variants]
    except Exception as e:
        logger.debug(f"Query expansion failed: {e}")
    return [query]
