from __future__ import annotations

import asyncio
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

        articles: list[Article] = []
        for entry in parsed.entries:
            title = str(entry.get("title", "")).strip()
            link = str(entry.get("link", "")).strip()
            published_at = entry_datetime(entry)
            if not title or not link or published_at is None:
                continue
            try:
                articles.append(
                    Article(
                        title=title,
                        url=link,
                        source_id=source["id"],
                        source_name=source.get("name", source["id"]),
                        category=source.get("category", "other"),
                        published_at=published_at,
                        summary=str(entry.get("summary", "")).strip(),
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
        return articles
