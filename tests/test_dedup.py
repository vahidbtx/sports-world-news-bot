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



def test_near_duplicate_headline_from_another_source_is_detected_within_36_hours():
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    article = Article(
        "سرمربی منچستریونایتد در آستانه اخراج قرار گرفت",
        "https://source-b.example/news/2",
        "source-b",
        now,
    )
    seen_stories = [{
        "title": "منچستریونایتد سرمربی خود را در آستانه اخراج قرار داد",
        "published_at": (now.replace(hour=16)).isoformat(),
    }]

    assert is_duplicate(article, set(), set(), seen_stories)


def test_near_duplicate_check_does_not_match_unrelated_or_old_stories():
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    article = Article(
        "تیم ملی والیبال ایران قهرمان شد",
        "https://source-b.example/news/3",
        "source-b",
        now,
    )
    seen_stories = [
        {
            "title": "سرمربی منچستریونایتد در آستانه اخراج قرار گرفت",
            "published_at": now.isoformat(),
        },
        {
            "title": "تیم ملی والیبال ایران قهرمان شد",
            "published_at": datetime(2026, 12, 20, tzinfo=timezone.utc).isoformat(),
        },
    ]

    assert not is_duplicate(article, set(), set(), seen_stories)
