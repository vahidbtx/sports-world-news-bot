from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

from sports_world.dedup import story_fingerprint
from sports_world.models import Article


class StateStore:
    def __init__(self, path: Path = Path("data/state.json")) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {
                "published_urls": [],
                "published_fingerprints": [],
                "published_stories": [],
                "pending": [],
                "send_journal": {},
            }
        state = json.loads(self.path.read_text(encoding="utf-8"))
        for key, default in (
            ("published_urls", []),
            ("published_fingerprints", []),
            ("published_stories", []),
            ("pending", []),
            ("send_journal", {}),
        ):
            state.setdefault(key, default)
        return state

    def save(self, state: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path: str | None = None
        try:
            with NamedTemporaryFile(
                "w", encoding="utf-8", dir=self.path.parent, delete=False
            ) as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)
                temp_path = handle.name
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_path, self.path)
        finally:
            if temp_path and os.path.exists(temp_path):
                os.unlink(temp_path)

    def mark_sending(self, state: dict[str, Any], article: Article) -> None:
        state["send_journal"][article.url] = {
            "status": "sending",
            "fingerprint": story_fingerprint(article),
            "started_at": datetime.now(timezone.utc).isoformat(),
        }
        self.save(state)

    def mark_uncertain(self, state: dict[str, Any], url: str, reason: str) -> None:
        previous = state["send_journal"].get(url, {})
        state["send_journal"][url] = {
            **previous,
            "status": "uncertain",
            "reason": reason[:300],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.save(state)

    def mark_expired(self, state: dict[str, Any], url: str, reason: str) -> None:
        state["send_journal"][url] = {
            "status": "expired",
            "reason": reason[:300],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        state["pending"] = [
            item for item in state["pending"]
            if not isinstance(item, dict) or item.get("url") != url
        ]
        self.save(state)

    def record_sent(
        self,
        state: dict[str, Any],
        article: Article,
        message_id: int,
    ) -> None:
        fingerprint = story_fingerprint(article)
        if article.url not in state["published_urls"]:
            state["published_urls"].append(article.url)
        if fingerprint not in state["published_fingerprints"]:
            state["published_fingerprints"].append(fingerprint)
        state["published_stories"].append({
            "title": article.title,
            "published_at": article.published_at.isoformat(),
            "url": article.url,
        })
        state["send_journal"][article.url] = {
            "status": "sent",
            "fingerprint": fingerprint,
            "telegram_message_id": int(message_id),
            "sent_at": datetime.now(timezone.utc).isoformat(),
        }
        state["pending"] = [
            item for item in state["pending"]
            if not isinstance(item, dict) or item.get("url") != article.url
        ]
        self.save(state)
