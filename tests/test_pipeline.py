import asyncio
import json
from datetime import datetime, timedelta, timezone

from sports_world.models import Article
from sports_world.pipeline import run_cycle
from sports_world.settings import Settings
from sports_world.state import StateStore


class FakeCollector:
    def __init__(self, articles):
        self.articles = articles

    async def collect(self, source):
        return self.articles


def make_settings(min_score=0):
    return Settings(
        telegram_bot_token="",
        telegram_chat_id="@donyaye_varzesh24",
        publish_enabled=False,
        min_publish_score=min_score,
        max_article_age_hours=18,
        request_timeout_seconds=1,
    )


def write_config(path, sources):
    path.write_text(json.dumps({"sources": sources}), encoding="utf-8")


def test_cycle_blocks_when_no_sources_are_enabled(tmp_path):
    config = tmp_path / "sources.json"
    write_config(config, [])

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
    ))

    assert result["status"] == "blocked_no_enabled_sources"
    assert result["enabled_sources"] == 0
    assert result["pending_added"] == 0


def test_cycle_adds_fresh_unique_candidate_to_pending(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = Article(
        "قهرمانی تاریخی تیم ملی",
        "https://example.com/sport/story?utm_source=rss",
        "test",
        now - timedelta(minutes=10),
        summary="شرح خبر ورزشی",
    )
    config = tmp_path / "sources.json"
    write_config(config, [{
        "id": "test", "feed_url": "https://example.com/rss",
        "enabled": True, "trusted": True,
    }])
    store = StateStore(tmp_path / "state.json")

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=store,
        collector=FakeCollector([article]),
        now=now,
    ))

    saved = store.load()
    assert result["status"] == "collection_completed"
    assert result["pending_added"] == 1
    assert len(saved["pending"]) == 1
    assert saved["pending"][0]["url"] == "https://example.com/sport/story"


def test_cycle_does_not_add_same_pending_article_twice(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = Article(
        "قهرمانی تاریخی تیم ملی",
        "https://example.com/sport/story",
        "test",
        now - timedelta(minutes=10),
        summary="شرح خبر ورزشی",
    )
    config = tmp_path / "sources.json"
    write_config(config, [{
        "id": "test", "feed_url": "https://example.com/rss",
        "enabled": True, "trusted": True,
    }])
    store = StateStore(tmp_path / "state.json")
    fake = FakeCollector([article])

    first = asyncio.run(run_cycle(make_settings(), config, store, fake, now))
    second = asyncio.run(run_cycle(make_settings(), config, store, fake, now))

    assert first["pending_added"] == 1
    assert second["pending_added"] == 0
    assert second["duplicates"] == 1
    assert len(store.load()["pending"]) == 1


def test_invalid_source_entries_do_not_abort_valid_sources(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = Article(
        "رکورد تاریخی ورزشکار ایرانی",
        "https://example.com/sport/record",
        "valid",
        now - timedelta(minutes=5),
    )
    config = tmp_path / "sources.json"
    write_config(config, [
        "not-an-object",
        {"enabled": True, "id": "missing-feed"},
        {"enabled": True, "id": "valid", "feed_url": "https://example.com/rss"},
    ])

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
        collector=FakeCollector([article]),
        now=now,
    ))

    assert result["status"] == "completed_with_source_errors"
    assert result["invalid_source_entries"] == 2
    assert result["enabled_sources"] == 1
    assert result["pending_added"] == 1


def test_old_and_future_articles_are_rejected_using_injected_clock(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    articles = [
        Article("خبر قدیمی", "https://example.com/old", "test", now - timedelta(hours=19)),
        Article("خبر آینده", "https://example.com/future", "test", now + timedelta(minutes=6)),
    ]
    config = tmp_path / "sources.json"
    write_config(config, [{
        "id": "test", "feed_url": "https://example.com/rss", "enabled": True,
    }])

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
        collector=FakeCollector(articles),
        now=now,
    ))

    assert result["rejected_old_or_future"] == 2
    assert result["pending_added"] == 0


def test_below_threshold_articles_are_counted_as_rejected(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = Article("گزارش معمولی تمرین", "https://example.com/training", "test", now)
    config = tmp_path / "sources.json"
    write_config(config, [{
        "id": "test", "feed_url": "https://example.com/rss", "enabled": True,
    }])

    result = asyncio.run(run_cycle(
        make_settings(min_score=100),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
        collector=FakeCollector([article]),
        now=now,
    ))

    assert result["rejected_below_score"] == 1
    assert result["pending_added"] == 0



def test_varzesh3_html_source_accepts_listing_url_without_rss_feed_url(tmp_path):
    now = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
    article = Article(
        "رکورد تاریخی ورزشکار ایرانی",
        "https://varzesh3.ir/news/2455002/sample-story",
        "varzesh3_news",
        now - timedelta(minutes=5),
        summary="شرح خبر ورزشی",
        source_name="ورزش سه",
    )
    config = tmp_path / "sources.json"
    write_config(config, [{
        "id": "varzesh3_news",
        "collector_type": "varzesh3_html",
        "listing_url": "https://www.varzesh3.ir/news",
        "enabled": True,
        "trusted": True,
    }])

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
        collector=FakeCollector([article]),
        now=now,
    ))

    assert result["status"] == "collection_completed"
    assert result["invalid_source_entries"] == 0
    assert result["enabled_sources"] == 1
    assert result["pending_added"] == 1
