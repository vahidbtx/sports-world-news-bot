from datetime import datetime, timezone
from sports_world.dedup import story_fingerprint, is_duplicate
from sports_world.models import Article


def test_fingerprint_normalizes_persian_title():
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    a = Article("تیم ملی قهرمان شد!", "https://a.example/news/1", "a", now)
    b = Article("تیم ملی قهرمان شد", "https://b.example/story/2", "b", now)
    assert story_fingerprint(a) == story_fingerprint(b)


def test_seen_url_is_duplicate():
    a = Article("عنوان", "https://example.com/a", "a", datetime.now(timezone.utc))
    assert is_duplicate(a, {a.url}, set())
