"""ContextRanker: scores collected context items by query relevance and recency."""
from __future__ import annotations

import re
from typing import Any

from ai.gemini_sdk import cosine_similarity, local_hash_embedding


def _toks(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{2,}", (text or "").lower()))


class ContextRanker:
    def rank(self, query: str, items: list[dict[str, Any]], *, top_k: int = 8) -> list[dict[str, Any]]:
        if not items:
            return []
        q_toks = _toks(query)
        q_vec = local_hash_embedding(query)
        scored = []
        for it in items:
            txt = str(it.get("text") or "")
            t_toks = _toks(txt)
            overlap = len(q_toks & t_toks) / max(1, len(q_toks)) if q_toks else 0.0
            sim = max(0.0, cosine_similarity(q_vec, local_hash_embedding(txt))) if q_toks else 0.0
            recency = float(it.get("recency", 0.5))
            score = round(0.45 * overlap + 0.25 * sim + 0.30 * recency, 4)
            scored.append({**it, "score": score})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:max(1, top_k)]


context_ranker = ContextRanker()
