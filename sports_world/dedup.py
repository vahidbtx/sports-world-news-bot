from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any, Iterable

from sports_world.models import Article


_STOP_WORDS = {
    "از", "به", "در", "با", "برای", "که", "و", "را", "این", "آن",
    "یک", "تا", "اما", "پس", "هم", "شد", "شده", "می", "کرد", "کرده",
    "اعلام", "گفت", "گفتند", "برابر", "مقابل", "امروز", "دیروز",
}


def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def story_fingerprint(article: Article) -> str:
    return hashlib.sha256(normalize_title(article.title).encode("utf-8")).hexdigest()


def _is_near_duplicate(left: str, right: str) -> bool:
    a = normalize_title(left)
    b = normalize_title(right)
    if not a or not b:
        return False
    if a == b:
        return True
    if SequenceMatcher(None, a, b).ratio() >= 0.84:
        return True

    tokens_a = {token for token in a.split() if len(token) > 1 and token not in _STOP_WORDS}
    tokens_b = {token for token in b.split() if len(token) > 1 and token not in _STOP_WORDS}
    if min(len(tokens_a), len(tokens_b)) < 3:
        return False
    shared = tokens_a & tokens_b
    if len(shared) < 3:
        return False
    containment = len(shared) / min(len(tokens_a), len(tokens_b))
    jaccard = len(shared) / len(tokens_a | tokens_b)
    return containment >= 0.75 and jaccard >= 0.50


def is_duplicate(
    article: Article,
    seen_urls: set[str],
    seen_fingerprints: set[str],
    seen_stories: Iterable[dict[str, Any]] | None = None,
    window_hours: int = 36,
) -> bool:
    if article.url in seen_urls or story_fingerprint(article) in seen_fingerprints:
        return True

    for story in seen_stories or ():
        if not isinstance(story, dict) or not isinstance(story.get("title"), str):
            continue
        try:
            published_at = datetime.fromisoformat(str(story.get("published_at")))
            if published_at.tzinfo is None:
                continue
        except (TypeError, ValueError):
            continue
        if abs((article.published_at - published_at).total_seconds()) > window_hours * 3600:
            continue
        if _is_near_duplicate(article.title, story["title"]):
            return True
    return False
