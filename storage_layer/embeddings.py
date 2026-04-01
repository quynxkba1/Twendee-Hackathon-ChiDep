"""Embedding function — supports local (sentence-transformers) and OpenAI."""
from __future__ import annotations

_ef = None


def get_embedding_function():
    global _ef
    if _ef is None:
        _ef = _build_embedding_function()
    return _ef


def _build_embedding_function():
    # Import settings lazily to avoid circular import at module load
    try:
        from config.settings import get_settings
        settings = get_settings()
        provider = settings.embedding_provider.lower()
        openai_key = settings.openai_api_key
        embedding_model = settings.openai_embedding_model
    except Exception:
        provider = "local"
        openai_key = ""
        embedding_model = "text-embedding-3-small"

    if provider == "openai" and openai_key:
        from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
        return OpenAIEmbeddingFunction(
            api_key=openai_key,
            model_name=embedding_model,
        )

    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    return SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
