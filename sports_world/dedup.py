from __future__ import annotations

import hashlib
import re
import unicodedata
from sports_world.models import Article


def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = re.sub(r"[^\\w\\s]", " ", value, flags=re.UNICODE)
    return " ".join(value.split())


def story_fingerprint(article: Article) -> str:
    return hashlib.sha256(normalize_title(article.title).encode("utf-8")).hexdigest()


def is_duplicate(article: Article, seen_urls: set[str], seen_fingerprints: set[str]) -> bool:
    return article.url in seen_urls or story_fingerprint(article) in seen_fingerprints
