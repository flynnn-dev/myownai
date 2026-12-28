"""Page Intelligence extractor (title, headings, clean text, tables, links, semantic DOM elements)."""
from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from browser.browser_manager import browser_manager
from browser.browser_security import detect_auth_or_captcha, sanitize_untrusted_text


def extract_html_intelligence(html: str, url: str, *, max_chars: int = 6000) -> dict:
    """Parse HTML into structured untrusted page intelligence."""
    soup = BeautifulSoup(html or "", "html.parser")
    title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:240]

    # Author & publication date metadata (only extracted when explicitly present; never invented)
    author = None
    for sel in (
        {"name": "author"},
        {"property": "article:author"},
        {"name": "twitter:creator"},
    ):
        tag = soup.find("meta", attrs=sel)
        if tag and tag.get("content"):
            author = str(tag["content"]).strip()[:120]
            break

    published_at = None
    for sel in (
        {"property": "article:published_time"},
        {"name": "date"},
        {"name": "publish_date"},
        {"name": "DC.date.issued"},
        {"itemprop": "datePublished"},
    ):
        tag = soup.find("meta", attrs=sel)
        if tag and tag.get("content"):
            published_at = str(tag["content"]).strip()[:60]
            break
    if not published_at:
        time_tag = soup.find("time", attrs={"datetime": True})
        if time_tag and time_tag.get("datetime"):
            published_at = str(time_tag["datetime"]).strip()[:60]

    # Strip non-content boilerplate before reading text
    for noise in soup(["script", "style", "noscript", "svg", "iframe"]):
        noise.decompose()

    headings = []
    for lvl in ("h1", "h2", "h3"):
        for h in soup.find_all(lvl):
            txt = " ".join(h.get_text(" ", strip=True).split())
            if txt:
                headings.append({"level": lvl, "text": txt[:160]})
            if len(headings) >= 35:
                break

    tables = []
    for tbl in soup.find_all("table")[:6]:
        headers = [th.get_text(" ", strip=True)[:80] for th in tbl.find_all("th")[:12]]
        rows = []
        for tr in tbl.find_all("tr")[:20]:
            cells = [td.get_text(" ", strip=True)[:120] for td in tr.find_all("td")[:12]]
            if cells:
                rows.append(cells)
        if headers or rows:
            tables.append({"headers": headers, "rows": rows})

    links = []
    seen_links: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = urljoin(url, str(a["href"]).strip())
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https"):
            continue
        if href in seen_links:
            continue
        seen_links.add(href)
        label = " ".join(a.get_text(" ", strip=True).split())[:100]
        links.append({"text": label or href, "href": href, "domain": (parsed.hostname or "").lower()})
        if len(links) >= 50:
            break

    main_node = soup.find("main") or soup.find("article") or soup.body or soup
    raw_text = main_node.get_text("\n", strip=True) if main_node else ""
    clean_text = sanitize_untrusted_text(raw_text, max_chars=max_chars)
    challenge = detect_auth_or_captcha(url, title, clean_text)

    return {
        "url": url,
        "title": title,
        "author": author,
        "published_at": published_at,
        "headings": headings,
        "tables": tables,
        "links": links,
        "untrusted_text": clean_text,
        "challenge": challenge,
        "untrusted": True,
    }


def read_current_page(*, max_chars: int = 6000) -> dict:
    """Read live DOM + extracted page intelligence from the active Playwright tab."""
    def _do():
        page = browser_manager.active_page_sync()
        html = page.content()
        url = page.url
        title = page.title()
        elements = page.evaluate(
            """() => {
                const out = [];
                const els = document.querySelectorAll('a, button, input, textarea, select, [role="button"], [role="link"]');
                for (const el of els) {
                    if (out.length >= 50) break;
                    const rect = el.getBoundingClientRect();
                    if (rect.width <= 0 || rect.height <= 0) continue;
                    const tag = el.tagName.toLowerCase();
                    const role = el.getAttribute('role') || (tag === 'a' ? 'link' : tag === 'button' ? 'button' : tag);
                    const label = (
                        el.getAttribute('aria-label') ||
                        el.innerText ||
                        el.getAttribute('placeholder') ||
                        el.getAttribute('name') ||
                        el.id ||
                        ''
                    ).trim().slice(0, 80);
                    const idPart = el.id ? '#' + CSS.escape(el.id) : '';
                    const namePart = !idPart && el.getAttribute('name') ? `${tag}[name="${el.getAttribute('name')}"]` : '';
                    out.push({
                        tag,
                        role,
                        type: el.getAttribute('type') || '',
                        label,
                        selector: idPart || namePart || (label ? `text=${label}` : tag),
                        href: tag === 'a' ? (el.getAttribute('href') || '').slice(0, 140) : '',
                    });
                }
                return out;
            }"""
        )
        return html, url, title, elements

    html, url, title, elements = browser_manager.run(_do)
    intel = extract_html_intelligence(html, url, max_chars=max_chars)
    if title and not intel["title"]:
        intel["title"] = title
    intel["elements"] = elements
    intel["detail"] = (
        f"Read \"{intel['title'] or url}\" ({len(intel['headings'])} headings, "
        f"{len(intel['links'])} links, {len(intel['tables'])} tables)."
    )
    return intel
