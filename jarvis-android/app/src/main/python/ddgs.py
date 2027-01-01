"""Small stand-in for the `ddgs` package (it has no Android build). OpenJarvis imports it as its spare search engine."""

import html
import re
from urllib.parse import parse_qs, urlparse

import httpx


def _clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip()


def parse(page):
    links = re.findall(r'<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', page, re.S)
    bodies = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)
    for i, (link, title) in enumerate(links):
        link = html.unescape(link)
        target = parse_qs(urlparse(link).query).get("uddg")
        yield {"title": _clean(title), "href": target[0] if target else link, "body": _clean(bodies[i]) if i < len(bodies) else ""}


class DDGS:
    def text(self, query, max_results=5):
        for attempt in range(3):
            try:
                reply = httpx.post("https://html.duckduckgo.com/html/", data={"q": query}, timeout=8, follow_redirects=True,
                                   headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36"})
                break
            except httpx.TransportError:  # mobile connections break now and then
                if attempt == 2:
                    raise
        reply.raise_for_status()
        return list(parse(reply.text))[:max_results]
