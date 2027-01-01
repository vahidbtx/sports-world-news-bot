from __future__ import annotations

import asyncio
import re
import unicodedata
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

import feedparser
import httpx

from sports_world.models import Article


_DOMAIN_NAMES = {
    "khabarvarzeshi.com": "خبر ورزشی",
    "varzesh3.ir": "ورزش سه",
}


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


def _persian_digits(value: str) -> str:
    return value.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789"))


def entry_datetime(entry: Any) -> datetime | None:
    for key in ("published", "updated"):
        raw = entry.get(key)
        if raw:
            try:
                value = parsedate_to_datetime(raw)
                if value.tzinfo is None:
                    value = value.replace(tzinfo=timezone.utc)
                return value.astimezone(timezone.utc)
            except (TypeError, ValueError, OverflowError):
                pass
    for key in ("published_parsed", "updated_parsed"):
        parsed = entry.get(key)
        if parsed:
            try:
                return datetime(*parsed[:6], tzinfo=timezone.utc)
            except (TypeError, ValueError, OverflowError):
                pass
    return None


def _entry_image(entry: Any) -> tuple[str, str]:
    """Return the best RSS image together with its own descriptive metadata."""
    candidates: list[tuple[int, str, str]] = []
    for media in entry.get("media_content", []) or []:
        if not isinstance(media, dict):
            continue
        media_type = str(media.get("type", "")).lower()
        url = str(media.get("url", "")).strip()
        context = " ".join(str(media.get(key, "")) for key in ("title", "description", "alt", "name"))
        if url and (media_type.startswith("image/") or not media_type):
            try:
                width = int(media.get("width", 0) or 0)
                height = int(media.get("height", 0) or 0)
            except (TypeError, ValueError):
                width = height = 0
            candidates.append((width * height, url, context))
    for media in entry.get("media_thumbnail", []) or []:
        if isinstance(media, dict):
            url = str(media.get("url", "")).strip()
            context = " ".join(str(media.get(key, "")) for key in ("title", "description", "alt", "name"))
            if url:
                candidates.append((0, url, context))
    for enclosure in entry.get("enclosures", []) or []:
        if isinstance(enclosure, dict):
            media_type = str(enclosure.get("type", "")).lower()
            url = str(enclosure.get("href", enclosure.get("url", ""))).strip()
            context = " ".join(str(enclosure.get(key, "")) for key in ("title", "description", "alt"))
            if url and media_type.startswith("image/"):
                candidates.append((0, url, context))
    for link in entry.get("links", []) or []:
        if isinstance(link, dict):
            media_type = str(link.get("type", "")).lower()
            url = str(link.get("href", "")).strip()
            context = " ".join(str(link.get(key, "")) for key in ("title", "description", "alt"))
            if url and media_type.startswith("image/"):
                candidates.append((0, url, context))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return (candidates[0][1], candidates[0][2]) if candidates else ("", "")


def _entry_image_url(entry: Any) -> str:
    return _entry_image(entry)[0]


def _deduplicate_summary(value: str) -> str:
    """Remove repeated sentences before summary scoring or display."""
    paragraphs: list[str] = []
    seen: set[str] = set()
    for raw in re.split(r"\n+|(?<=[.!؟])\s+", value or ""):
        sentence = " ".join(raw.split()).strip(" ،؛")
        normalized = sentence.replace("ي", "ی").replace("ك", "ک").casefold()
        if sentence and normalized not in seen:
            seen.add(normalized)
            paragraphs.append(sentence)
    return " ".join(paragraphs)


class _ArticleMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.meta: dict[str, str] = {}
        self.image_alt = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): (value or "") for key, value in attrs}
        if tag.lower() == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            if key and values.get("content"):
                self.meta[key] = values["content"].strip()
        elif tag.lower() == "img" and not self.image_alt:
            self.image_alt = (values.get("alt") or values.get("title") or "").strip()


class RSSCollector:
    def __init__(self, timeout_seconds: float = 25.0, retries: int = 1) -> None:
        if timeout_seconds <= 0 or retries < 0:
            raise ValueError("Invalid RSS timeout or retry count")
        self.timeout_seconds = timeout_seconds
        self.retries = retries

    async def collect(self, source: dict[str, Any]) -> list[Article]:
        timeout = httpx.Timeout(self.timeout_seconds, connect=self.timeout_seconds)
        last_error: httpx.TransportError | None = None

        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": "SportsWorldNewsBot/0.1 (+https://github.com/vahidbtx/sports-world-news-bot)"},
        ) as client:
            for attempt in range(self.retries + 1):
                try:
                    response = await client.get(source["feed_url"])
                    response.raise_for_status()
                    break
                except httpx.TransportError as exc:
                    last_error = exc
                    if attempt >= self.retries:
                        raise
                    await asyncio.sleep(min(2 ** attempt, 4))
            else:
                if last_error is not None:
                    raise last_error
                raise RuntimeError("RSS request ended without a response")

        parsed = feedparser.parse(response.content)
        if parsed.bozo and not parsed.entries:
            raise ValueError(f"Invalid feed: {source['id']}")

        allowed_domains = {
            str(domain).lower().removeprefix("www.")
            for domain in source.get("allowed_domains", [])
            if isinstance(domain, str) and domain.strip()
        }
        articles: list[Article] = []
        for entry in parsed.entries:
            title = str(entry.get("title", "")).strip()
            link = str(entry.get("link", "")).strip()
            published_at = entry_datetime(entry)
            if not title or not link or published_at is None:
                continue
            host = _host(link)
            if allowed_domains and host not in allowed_domains:
                continue
            if allowed_domains and not any(host == domain or host.endswith("." + domain) for domain in allowed_domains):
                continue
            publisher_name = _DOMAIN_NAMES.get(host, host) if allowed_domains else source.get("name", source["id"])
            image_url, image_context = _entry_image(entry)
            try:
                articles.append(
                    Article(
                        title=title,
                        url=link,
                        source_id=source["id"],
                        source_name=publisher_name,
                        category=source.get("category", "other"),
                        published_at=published_at,
                        summary=_deduplicate_summary(str(entry.get("summary", "")).strip()),
                        image_url=image_url,
                        image_context=image_context,
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return articles


class _Varzesh3ListingParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.items: list[dict[str, str]] = []
        self.current: dict[str, str] | None = None
        self.text_tail = ""

    def _finish(self) -> None:
        if self.current is not None:
            self.current["summary"] = _deduplicate_summary(self.current.get("summary", ""))
            self.items.append(self.current)
            self.current = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        attrs_map = dict(attrs)
        href = attrs_map.get("href") or ""
        if self.current is not None:
            self._finish()
        absolute_url = urljoin("https://www.varzesh3.ir/news", href)
        parsed_url = urlsplit(absolute_url)
        if (
            _host(absolute_url) == "varzesh3.ir"
            and re.match(r"^/news/[0-9]+/", parsed_url.path)
        ):
            self.current = {
                "url": absolute_url,
                "title": "",
                "summary": "",
                "relative_time": self.text_tail[-120:],
            }

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self.current is not None:
            self.current["anchor_closed"] = "1"

    def handle_data(self, data: str) -> None:
        clean = " ".join(data.split())
        if not clean:
            return
        if self.current is not None:
            if self.current.get("anchor_closed") == "1":
                self.current["summary"] += " " + clean
            else:
                self.current["title"] += " " + clean
        self.text_tail = (self.text_tail + " " + clean)[-300:]

    def close(self) -> None:
        super().close()
        self._finish()


def parse_varzesh3_listing(
    html: str,
    now: datetime | None = None,
    base_url: str = "https://www.varzesh3.ir/news",
) -> list[Article]:
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        raise ValueError("Listing clock must be timezone-aware")
    clock = clock.astimezone(timezone.utc)
    parser = _Varzesh3ListingParser()
    parser.feed(html)
    parser.close()
    articles: list[Article] = []
    for item in parser.items:
        title = " ".join(item.get("title", "").split())
        summary = _deduplicate_summary(item.get("summary", ""))
        relative = _persian_digits(item.get("relative_time", ""))
        match = re.search(r"(\d+)\s*(دقیقه|ساعت|روز)\s*پیش", relative)
        if not title or not match:
            continue
        amount = int(match.group(1))
        unit = match.group(2)
        delta = {
            "دقیقه": timedelta(minutes=amount),
            "ساعت": timedelta(hours=amount),
            "روز": timedelta(days=amount),
        }[unit]
        published_at = clock - delta
        try:
            articles.append(Article(
                title=title,
                url=urljoin(base_url, item["url"]),
                source_id="varzesh3_news",
                source_name="ورزش سه",
                published_at=published_at,
                summary=summary[:1200],
                category="sports",
            ))
        except (KeyError, TypeError, ValueError):
            continue
    return articles


class Varzesh3HTMLCollector:
    def __init__(self, timeout_seconds: float = 25.0) -> None:
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")
        self.timeout_seconds = timeout_seconds

    async def collect(self, source: dict[str, Any]) -> list[Article]:
        url = str(source.get("listing_url", "https://www.varzesh3.ir/news"))
        if _host(url) != "varzesh3.ir":
            raise ValueError("Varzesh3 collector only accepts the official varzesh3.ir host")
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout_seconds, connect=self.timeout_seconds),
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; SportsWorldNewsBot/0.1)"},
        ) as client:
            response = await client.get(url)
            response.raise_for_status()
        if _host(str(response.url)) != "varzesh3.ir":
            raise ValueError("Varzesh3 listing redirected outside the official domain")
        return parse_varzesh3_listing(response.text, base_url=str(response.url))

    async def enrich_article(self, article: Article) -> None:
        """Fetch article-specific image metadata; missing or unrelated alt text means text-only."""
        if article.source_id != "varzesh3_news":
            return
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(self.timeout_seconds, connect=self.timeout_seconds),
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; SportsWorldNewsBot/0.1)"},
            ) as client:
                response = await client.get(article.url)
                response.raise_for_status()
            if _host(str(response.url)) != "varzesh3.ir":
                return
            parser = _ArticleMetadataParser()
            parser.feed(response.text[:700000])
            image_url = parser.meta.get("og:image") or parser.meta.get("twitter:image") or ""
            image_context = (
                parser.meta.get("og:image:alt")
                or parser.meta.get("twitter:image:alt")
                or parser.image_alt
            )
            if image_url.startswith("//"):
                image_url = "https:" + image_url
            from sports_world.media import image_matches_story
            if image_url.startswith("https://") and image_matches_story(article.title, image_context):
                article.image_url = image_url
                article.image_context = image_context
        except (httpx.HTTPError, OSError, ValueError):
            return


class CompositeCollector:
    def __init__(self, timeout_seconds: float = 25.0) -> None:
        self.rss = RSSCollector(timeout_seconds)
        self.varzesh3 = Varzesh3HTMLCollector(timeout_seconds)

    async def collect(self, source: dict[str, Any]) -> list[Article]:
        if source.get("collector_type") == "varzesh3_html":
            return await self.varzesh3.collect(source)
        return await self.rss.collect(source)

    async def enrich_article(self, article: Article) -> None:
        await self.varzesh3.enrich_article(article)
