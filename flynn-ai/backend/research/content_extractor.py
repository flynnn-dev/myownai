"""Webpage intelligence extraction & factual source-type classification."""
from __future__ import annotations

from urllib.parse import urlparse

from browser.page_reader import extract_html_intelligence

_GOV_TLDS = (".gov", ".mil", ".gov.uk", ".gov.au", ".gov.ca", ".europa.eu")
_ACADEMIC_TLDS = (".edu", ".ac.uk", ".edu.au")
_ACADEMIC_DOMAINS = ("arxiv.org", "scholar.google.com", "doi.org", "ieee.org", "acm.org", "pubmed.ncbi.nlm.nih.gov", "nature.com", "springer.com")
_NEWS_DOMAINS = (
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "nytimes.com", "wsj.com",
    "ft.com", "bloomberg.com", "theguardian.com", "npr.org", "arstechnica.com",
    "wired.com", "techcrunch.com", "theverge.com",
)
_COMMUNITY_DOMAINS = (
    "stackoverflow.com", "stackexchange.com", "reddit.com", "news.ycombinator.com",
    "dev.to", "medium.com", "hashnode.dev", "quora.com", "wikipedia.org",
)
_OFFICIAL_DOC_DOMAINS = (
    "laravel.com", "python.org", "docs.python.org", "fastapi.tiangolo.com", "react.dev",
    "typescriptlang.org", "nodejs.org", "learn.microsoft.com", "developer.mozilla.org",
    "playwright.dev", "pypi.org",
)


def classify_source(url: str, title: str = "") -> tuple[str, str]:
    """Deterministically classify source domain category without trusting AI assertions."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()

    if any(host.endswith(suf) for suf in _GOV_TLDS):
        return "government", "Government / public-sector domain — verify applicability & publication date."
    if any(host.endswith(suf) for suf in _ACADEMIC_TLDS) or any(host == d or host.endswith("." + d) for d in _ACADEMIC_DOMAINS):
        return "academic", "Academic or research repository — check peer-review status and publication year."
    if any(host == d or host.endswith("." + d) for d in _NEWS_DOMAINS):
        return "established_news", "Established news publication — cross-check technical claims against primary docs."
    if host.startswith("docs.") or host.startswith("developer.") or any(host == d or host.endswith("." + d) for d in _OFFICIAL_DOC_DOMAINS) or "/docs" in path or "/documentation" in path:
        return "official_docs", "Official/primary documentation domain — check version selector and update date."
    if host == "github.com" or host.endswith(".github.com"):
        if "/issues" in path or "/discussions" in path:
            return "community", "GitHub issue/discussion thread — user-contributed context; verify against docs."
        return "official_docs", "Repository / README source — verify whether repository is official."
    if any(host == d or host.endswith("." + d) for d in _COMMUNITY_DOMAINS):
        if "wikipedia.org" in host:
            return "community", "Community encyclopedia — useful overview; follow primary citations."
        return "community", "Community discussion / blog — corroborate claims against primary sources."
    return "company_website", "Company or product website — verify marketing/pricing claims independently."


def extract_source_record(html: str, url: str, *, accessed_at: str, snippet: str = "") -> dict:
    intel = extract_html_intelligence(html, url, max_chars=7000)
    domain = (urlparse(url).hostname or "").lower()
    src_type, reliability = classify_source(url, intel.get("title", ""))
    return {
        "url": url,
        "title": intel.get("title") or domain or url,
        "domain": domain,
        "source_type": src_type,
        "reliability_note": reliability,
        "author": intel.get("author"),
        "published_at": intel.get("published_at"),
        "snippet": snippet[:400],
        "content_excerpt": intel.get("untrusted_text", ""),
        "headings": intel.get("headings", []),
        "tables": intel.get("tables", []),
        "links": intel.get("links", []),
        "challenge": intel.get("challenge"),
        "accessed_at": accessed_at,
    }
