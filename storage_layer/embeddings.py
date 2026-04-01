"""Local embedding function using sentence-transformers via ChromaDB."""
from __future__ import annotations

from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

_ef: SentenceTransformerEmbeddingFunction | None = None


def get_embedding_function() -> SentenceTransformerEmbeddingFunction:
    global _ef
    if _ef is None:
        _ef = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
    return _ef
