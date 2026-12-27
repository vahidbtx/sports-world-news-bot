from __future__ import annotations
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from sports_world.models import Article
from sports_world.dedup import story_fingerprint


class StateStore:
    def __init__(self, path: Path = Path("data/state.json")) -> None:
        self.path = path

    def load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {"published_urls": [], "published_fingerprints": [], "pending": [], "send_journal": {}}
        state = json.loads(self.path.read_text(encoding="utf-8"))
        for key, default in (("published_urls", []), ("published_fingerprints", []), ("pending", []), ("send_journal", {})):
            state.setdefault(key, default)
        return state

    def save(self, state: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent, delete=False) as handle:
            json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=True)
            temp_path = handle.name
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, self.path)

    def record_sent(self, state: dict[str, Any], article: Article, message_id: int) -> None:
        state["published_urls"].append(article.url)
        state["published_fingerprints"].append(story_fingerprint(article))
        state["send_journal"][article.url] = {"status": "sent", "telegram_message_id": message_id}
        self.save(state)
