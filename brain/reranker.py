"""Cross-encoder reranker for improving RAG result relevance."""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_reranker = None
_reranker_loaded = False


def _get_reranker():
    global _reranker, _reranker_loaded
    if _reranker_loaded:
        return _reranker
    _reranker_loaded = True
    try:
        from sentence_transformers import CrossEncoder
        _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", max_length=512)
        logger.info("Reranker loaded: cross-encoder/ms-marco-MiniLM-L-6-v2")
    except Exception as e:
        logger.warning(f"Could not load cross-encoder reranker: {e}. Using distance-based ranking.")
        _reranker = None
    return _reranker


def rerank(query: str, results: list[dict], top_k: int = 10) -> list[dict]:
    """
    Rerank results using cross-encoder scores.
    Falls back to original distance-based order if reranker unavailable.
    """
    if not results:
        return results

    reranker = _get_reranker()
    if reranker is None:
        return results[:top_k]

    try:
        pairs = [(query, r.get("document", "")[:512]) for r in results]
        scores = reranker.predict(pairs)
        ranked = sorted(zip(scores, results), key=lambda x: x[0], reverse=True)
        reranked = [r for _, r in ranked[:top_k]]
        # Attach reranker score for debugging
        for score, r in zip(sorted(scores, reverse=True), reranked):
            r["reranker_score"] = round(float(score), 4)
        return reranked
    except Exception as e:
        logger.warning(f"Reranking failed: {e}")
        return results[:top_k]
