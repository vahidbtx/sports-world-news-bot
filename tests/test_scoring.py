from datetime import datetime, timedelta, timezone

from sports_world.models import Article
from sports_world.scoring import score_article


def make_article(now: datetime, age_hours: int, summary: str = "") -> Article:
    return Article(
        title="گزارش مسابقات لیگ والیبال",
        url="https://example.com/sports/volleyball",
        source_id="trusted_sports_source",
        published_at=now - timedelta(hours=age_hours),
        summary=summary,
        category="sports",
    )


def test_recent_trusted_sports_article_with_context_meets_default_threshold():
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = make_article(now, age_hours=1, summary="جزئیات کامل مسابقه و نتایج دو تیم. " * 8)

    score = score_article(article, trusted_source=True, now=now)

    assert score == 73
    assert score >= 60


def test_untrusted_source_does_not_receive_trusted_source_weight():
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = make_article(now, age_hours=1, summary="جزئیات کامل مسابقه و نتایج دو تیم. " * 8)

    score = score_article(article, trusted_source=False, now=now)

    assert score == 58
    assert score < 60


def test_article_priority_decays_as_publication_age_increases():
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    fresh = make_article(now, age_hours=1, summary="جزئیات کامل مسابقه و نتایج دو تیم. " * 8)
    older = make_article(now, age_hours=8, summary="جزئیات کامل مسابقه و نتایج دو تیم. " * 8)

    fresh_score = score_article(fresh, trusted_source=True, now=now)
    older_score = score_article(older, trusted_source=True, now=now)

    assert fresh_score > older_score
