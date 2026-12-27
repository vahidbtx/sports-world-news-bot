from __future__ import annotations

from datetime import datetime, timezone

from sports_world.models import Article

IMPACT_TERMS = {
    "قهرمان", "قهرمانی", "مصدومیت", "محرومیت", "انتقال", "استعفا",
    "اخراج", "رکورد", "صعود", "حذف", "فینال", "مدال", "درگذشت",
    "تعلیق", "قرارداد", "رسمی", "تأیید",
}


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
    impact_score = min(25, sum(5 for term in IMPACT_TERMS if term in article.title))
    context_score = 10 if len(article.summary) >= 180 else 0
    article.score = min(100, recency + source_score + impact_score + context_score)
    return article.score
