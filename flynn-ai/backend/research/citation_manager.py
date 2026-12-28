"""Source citation registry and claim grounding verification."""
from __future__ import annotations


class CitationRegistry:
    """Binds numeric [1..N] references strictly to collected source records."""

    def __init__(self, sources: list[dict]):
        self.sources = list(sources)
        self.by_index: dict[int, dict] = {idx: src for idx, src in enumerate(self.sources, start=1)}
        self.by_url: dict[str, int] = {}
        for idx, src in self.by_index.items():
            if src.get("url"):
                self.by_url[src["url"]] = idx

    def ground_claim(self, claim: dict) -> dict:
        raw_indices = claim.get("source_indices") or []
        raw_urls = claim.get("source_urls") or []
        valid_indices: list[int] = []
        valid_urls: list[str] = []

        for idx in raw_indices:
            try:
                i = int(idx)
            except (TypeError, ValueError):
                continue
            if i in self.by_index and i not in valid_indices:
                valid_indices.append(i)
                u = self.by_index[i].get("url")
                if u and u not in valid_urls:
                    valid_urls.append(u)

        for u in raw_urls:
            if isinstance(u, str) and u in self.by_url:
                i = self.by_url[u]
                if i not in valid_indices:
                    valid_indices.append(i)
                if u not in valid_urls:
                    valid_urls.append(u)

        return {
            "claim": str(claim.get("claim") or "").strip(),
            "category": claim.get("category") if claim.get("category") in ("fact", "assumption", "comparison") else "fact",
            "supported": bool(valid_indices),
            "source_indices": valid_indices,
            "source_urls": valid_urls,
        }

    def ground_urls(self, urls: list[str]) -> list[str]:
        return [u for u in urls if isinstance(u, str) and u in self.by_url]

    def references(self) -> list[dict]:
        return [
            {
                "index": idx,
                "url": s.get("url", ""),
                "title": s.get("title") or s.get("url", ""),
                "domain": s.get("domain", ""),
                "source_type": s.get("source_type", "company_website"),
                "reliability_note": s.get("reliability_note", ""),
                "author": s.get("author"),
                "published_at": s.get("published_at"),
                "accessed_at": s.get("accessed_at", ""),
            }
            for idx, s in self.by_index.items()
        ]
