from __future__ import annotations

from datetime import datetime, timezone
import re

from sports_world.models import Article

CORE_IMPACT_TERMS = {
    "قهرمان", "قهرمانی", "مصدومیت", "محرومیت", "انتقال", "استعفا",
    "اخراج", "رکورد", "صعود", "حذف", "فینال", "مدال", "درگذشت",
    "تعلیق", "قرارداد رسمی", "تمدید قرارداد", "شکست", "پیروزی",
    "تساوی", "صعود کرد", "حذف شد", "مصدوم شد", "محروم شد",
}

IMPACT_TERMS = CORE_IMPACT_TERMS


def score_article(
    article: Article,
    trusted_source: bool,
    now: datetime | None = None,
) -> int:
    """Assign a deterministic, rule-based priority score to an article."""
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        raise ValueError("Scoring time must be timezone-aware")
    clock = clock.astimezone(timezone.utc)
    age_hours = max(0.0, (clock - article.published_at).total_seconds() / 3600)
    recency = max(0, 30 - int(age_hours * 2))
    source_score = 25 if trusted_source else 10
    title = article.title.replace("ي", "ی").replace("ك", "ک")
    if not any(term in title for term in CORE_IMPACT_TERMS):
        article.score = 0
        return article.score

    sentences: list[str] = []
    seen_sentences: set[str] = set()
    for raw in re.split(r"(?<=[.!؟۔])\s+|\n+", article.summary):
        sentence = " ".join(raw.split()).strip()
        normalized = sentence.replace("ي", "ی").replace("ك", "ک").casefold()
        if sentence and normalized not in seen_sentences:
            seen_sentences.add(normalized)
            sentences.append(sentence)
    distinct_summary = " ".join(sentences)
    impact_score = min(25, sum(5 for term in IMPACT_TERMS if term in title))
    context_score = 10 if len(distinct_summary) >= 180 and len(sentences) >= 2 else 0
    article.score = min(100, recency + source_score + impact_score + context_score)
    return article.score
