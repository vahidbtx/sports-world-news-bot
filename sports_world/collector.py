from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
import feedparser
import httpx
from sports_world.models import Article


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


class RSSCollector:
    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def collect(self, source: dict[str, str]) -> list[Article]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds, follow_redirects=True,
            headers={"User-Agent": "SportsWorldNewsBot/0.1"}) as client:
            response = await client.get(source["feed_url"])
            response.raise_for_status()
        parsed = feedparser.parse(response.content)
        if parsed.bozo and not parsed.entries:
            raise ValueError(f"Invalid feed: {source['id']}")
        articles: list[Article] = []
        for entry in parsed.entries:
            title, link = str(entry.get("title", "")).strip(), str(entry.get("link", "")).strip()
            published_at = entry_datetime(entry)
            if not title or not link or published_at is None:
                continue
            try:
                articles.append(Article(title=title, url=link, source_id=source["id"],
                    source_name=source.get("name", source["id"]), category=source.get("category", "other"),
                    published_at=published_at, summary=str(entry.get("summary", "")).strip()))
            except (KeyError, TypeError, ValueError):
                continue
        return articles
