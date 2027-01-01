from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError(f"Invalid article URL: {url!r}")
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), host, path, "", ""))


@dataclass(slots=True)
class Article:
    title: str
    url: str
    source_id: str
    published_at: datetime
    summary: str = ""
    category: str = "other"
    source_name: str = ""
    score: int = 0
    image_url: str = ""
    image_context: str = ""

    def __post_init__(self) -> None:
        self.title = " ".join(self.title.split())
        self.url = canonicalize_url(self.url)
        if self.published_at.tzinfo is None:
            self.published_at = self.published_at.replace(tzinfo=timezone.utc)
        self.published_at = self.published_at.astimezone(timezone.utc)
        if not self.title:
            raise ValueError("Article title cannot be empty")
