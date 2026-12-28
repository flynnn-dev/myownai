"""Web search engine supporting Tavily, Brave, Serper, SearXNG, and open public REST APIs."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx

from ai.planner import parse_model_output
from ai.provider import ChatMessage, ProviderError, ProviderManager
from config import config
from database import db

log = logging.getLogger("flynn.research.search")

_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "ref"}
_URL_IN_TEXT_RE = re.compile(r"https?://[^\s<>\"'()]+")


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    qs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if k.lower() not in _TRACKING_PARAMS]
    return urlunparse((scheme, netloc, path, "", urlencode(qs), ""))


def available_providers() -> list[dict]:
    return [
        {"id": "tavily", "label": "Tavily Search API", "configured": bool(config.tavily_api_key)},
        {"id": "brave", "label": "Brave Search API", "configured": bool(config.brave_search_api_key)},
        {"id": "serper", "label": "Serper Google API", "configured": bool(config.serper_api_key)},
        {"id": "searxng", "label": "SearXNG Instance", "configured": bool(config.searxng_url)},
        {"id": "open_public", "label": "Open Public APIs (Wikipedia + GitHub)", "configured": True},
    ]


def resolve_provider(preferred: str = "auto") -> str:
    p = (preferred or "auto").lower()
    if p != "auto":
        if p == "tavily" and config.tavily_api_key:
            return "tavily"
        if p == "brave" and config.brave_search_api_key:
            return "brave"
        if p == "serper" and config.serper_api_key:
            return "serper"
        if p == "searxng" and config.searxng_url:
            return "searxng"
        if p == "open_public":
            return "open_public"
    if config.tavily_api_key:
        return "tavily"
    if config.brave_search_api_key:
        return "brave"
    if config.serper_api_key:
        return "serper"
    if config.searxng_url:
        return "searxng"
    return "open_public"


async def generate_search_queries(manager: ProviderManager | None, objective: str) -> list[str]:
    """Generate 2-4 focused search queries for the research objective."""
    clean = " ".join(objective.strip().split())
    urls = _URL_IN_TEXT_RE.findall(clean)
    fallback = [clean[:140]]
    if "laravel" in clean.lower():
        fallback = ["Laravel official documentation installation", "Laravel composer create-project Herd Docker Sail"]

    if manager is None:
        return fallback

    prompt = (
        "Generate 2 to 4 concise web search queries for the user's research objective.\n"
        'Return ONLY JSON: {"queries": ["query 1", "query 2"]}'
    )
    messages: list[ChatMessage] = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": f"Research objective: {clean}"},
    ]
    try:
        res = await manager.complete(messages, json_mode=True)
        data, ok = parse_model_output(res.text)
        if ok and isinstance(data, dict) and isinstance(data.get("queries"), list):
            qs = [str(q).strip()[:140] for q in data["queries"] if str(q).strip()][:4]
            if qs:
                for u in urls[:2]:
                    if u not in qs:
                        qs.append(u)
                return qs
    except ProviderError:
        pass
    return fallback


async def _search_tavily(query: str, max_results: int) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            json={"api_key": config.tavily_api_key, "query": query, "max_results": max_results, "search_depth": "basic"},
        )
        resp.raise_for_status()
        items = resp.json().get("results") or []
    return [
        {"url": r.get("url", ""), "title": r.get("title", ""), "snippet": r.get("content", ""), "provider": "tavily"}
        for r in items if r.get("url")
    ]


async def _search_brave(query: str, max_results: int) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": config.brave_search_api_key, "Accept": "application/json"},
            params={"q": query, "count": min(20, max_results)},
        )
        resp.raise_for_status()
        items = resp.json().get("web", {}).get("results") or []
    return [
        {"url": r.get("url", ""), "title": r.get("title", ""), "snippet": r.get("description", ""), "provider": "brave"}
        for r in items if r.get("url")
    ]


async def _search_serper(query: str, max_results: int) -> list[dict]:
    async with httpx.AsyncClient(timeout=20) as client:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": config.serper_api_key, "Content-Type": "application/json"},
            json={"q": query, "num": min(10, max_results)},
        )
        resp.raise_for_status()
        items = resp.json().get("organic") or []
    return [
        {"url": r.get("link", ""), "title": r.get("title", ""), "snippet": r.get("snippet", ""), "provider": "serper"}
        for r in items if r.get("link")
    ]


async def _search_searxng(query: str, max_results: int) -> list[dict]:
    base = config.searxng_url
    host = (urlparse(base).hostname or "").lower()
    trust_env = host not in ("127.0.0.1", "localhost", "::1")
    async with httpx.AsyncClient(timeout=20, trust_env=trust_env) as client:
        resp = await client.get(f"{base}/search", params={"q": query, "format": "json"})
        resp.raise_for_status()
        items = resp.json().get("results") or []
    return [
        {"url": r.get("url", ""), "title": r.get("title", ""), "snippet": r.get("content", ""), "provider": "searxng"}
        for r in items[:max_results] if r.get("url")
    ]


async def _search_open_public(query: str, max_results: int) -> list[dict]:
    """Authorized open REST APIs (Wikipedia + GitHub Search) when no web search API key is set."""
    results: list[dict] = []
    # 1. Include any explicit URLs mentioned directly in the query
    for u in _URL_IN_TEXT_RE.findall(query):
        results.append({"url": u, "title": u, "snippet": "Direct URL from query", "provider": "open_public"})

    headers = {"User-Agent": "FLYNN-AI/3.0 (Local Desktop Research Assistant)"}
    async with httpx.AsyncClient(timeout=12, headers=headers) as client:
        # 2. Wikipedia Search API
        try:
            wresp = await client.get(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": query[:120], "srlimit": 3, "format": "json"},
            )
            if wresp.status_code == 200:
                for hit in wresp.json().get("query", {}).get("search", []):
                    title = hit.get("title", "")
                    if title:
                        slug = title.replace(" ", "_")
                        snippet = re.sub(r"<[^>]+>", "", hit.get("snippet", ""))
                        results.append({
                            "url": f"https://en.wikipedia.org/wiki/{slug}",
                            "title": f"{title} — Wikipedia",
                            "snippet": snippet,
                            "provider": "open_public",
                        })
        except Exception as exc:
            log.debug("Wikipedia search skipped: %s", exc)

        # 3. GitHub Public Repository Search API (discovers official project homepages & docs)
        try:
            gresp = await client.get(
                "https://api.github.com/search/repositories",
                params={"q": query[:100], "sort": "stars", "order": "desc", "per_page": 3},
            )
            if gresp.status_code == 200:
                for repo in gresp.json().get("items", []):
                    hp = (repo.get("homepage") or "").strip()
                    if hp.startswith(("http://", "https://")):
                        results.append({
                            "url": hp,
                            "title": f"{repo.get('full_name', '')} Official Site",
                            "snippet": repo.get("description") or "",
                            "provider": "open_public",
                        })
                    if repo.get("html_url"):
                        results.append({
                            "url": repo["html_url"],
                            "title": f"{repo.get('full_name', '')} (GitHub)",
                            "snippet": repo.get("description") or "",
                            "provider": "open_public",
                        })
        except Exception as exc:
            log.debug("GitHub search skipped: %s", exc)

    # Deduplicate by normalized URL
    deduped = []
    seen: set[str] = set()
    for r in results:
        nu = normalize_url(r["url"])
        if nu not in seen:
            seen.add(nu)
            r["normalized_url"] = nu
            deduped.append(r)
        if len(deduped) >= max_results:
            break
    return deduped


async def search_web(
    query: str,
    *,
    preferred_provider: str = "auto",
    max_results: int = 6,
    use_cache: bool = True,
) -> dict:
    provider = resolve_provider(preferred_provider)
    cache_key = hashlib.sha256(f"{provider}:{query.strip().lower()}:{max_results}".encode("utf-8")).hexdigest()
    now = time.time()

    if use_cache and config.search_cache_ttl > 0:
        cached = db.query_one("SELECT * FROM search_cache WHERE cache_key=?", (cache_key,))
        if cached and now - float(cached["created_at"]) <= config.search_cache_ttl:
            return {
                "provider": cached["provider"],
                "cached": True,
                "results": json.loads(cached["results_json"]),
                "note": _provider_note(cached["provider"]),
            }

    if provider == "tavily":
        raw = await _search_tavily(query, max_results)
    elif provider == "brave":
        raw = await _search_brave(query, max_results)
    elif provider == "serper":
        raw = await _search_serper(query, max_results)
    elif provider == "searxng":
        raw = await _search_searxng(query, max_results)
    else:
        raw = await _search_open_public(query, max_results)

    deduped = []
    seen: set[str] = set()
    for r in raw:
        u = r.get("url", "").strip()
        if not u:
            continue
        nu = normalize_url(u)
        if nu in seen:
            continue
        seen.add(nu)
        deduped.append({**r, "normalized_url": nu})

    db.execute(
        "INSERT INTO search_cache(cache_key, provider, results_json, created_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(cache_key) DO UPDATE SET results_json=excluded.results_json, created_at=excluded.created_at",
        (cache_key, provider, json.dumps(deduped), now),
    )
    return {"provider": provider, "cached": False, "results": deduped, "note": _provider_note(provider)}


def _provider_note(provider: str) -> str:
    if provider == "open_public":
        return (
            "Using open public APIs (Wikipedia + GitHub) because no dedicated web search API key "
            "(TAVILY_API_KEY, BRAVE_SEARCH_API_KEY, SERPER_API_KEY, or SEARXNG_URL) is configured."
        )
    return f"Search powered by {provider}."
