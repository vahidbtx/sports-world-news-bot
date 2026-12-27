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


def make_settings():
    return Settings(
        telegram_bot_token="",
        telegram_chat_id="@donyaye_varzesh24",
        publish_enabled=False,
        min_publish_score=0,
        max_article_age_hours=18,
        request_timeout_seconds=1,
    )


def test_cycle_blocks_when_no_sources_are_enabled(tmp_path):
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({"sources": []}), encoding="utf-8")

    result = asyncio.run(run_cycle(
        make_settings(),
        config_path=config,
        state_store=StateStore(tmp_path / "state.json"),
    ))

    assert result["status"] == "blocked_no_enabled_sources"
    assert result["enabled_sources"] == 0
    assert result["pending_added"] == 0


def test_cycle_adds_fresh_unique_candidate_to_pending(tmp_path):
    now = datetime.now(timezone.utc)
    article = Article(
        "قهرمانی تاریخی تیم ملی",
        "https://example.com/sport/story?utm_source=rss",
        "test",
        now - timedelta(minutes=10),
        summary="شرح خبر ورزشی",
    )
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({
        "sources": [{"id": "test", "feed_url": "https://example.com/rss", "enabled": True, "trusted": True}]
    }), encoding="utf-8")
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
    now = datetime.now(timezone.utc)
    article = Article(
        "قهرمانی تاریخی تیم ملی",
        "https://example.com/sport/story",
        "test",
        now - timedelta(minutes=10),
        summary="شرح خبر ورزشی",
    )
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({
        "sources": [{"id": "test", "feed_url": "https://example.com/rss", "enabled": True, "trusted": True}]
    }), encoding="utf-8")
    store = StateStore(tmp_path / "state.json")
    fake = FakeCollector([article])

    first = asyncio.run(run_cycle(make_settings(), config, store, fake, now))
    second = asyncio.run(run_cycle(make_settings(), config, store, fake, now))

    assert first["pending_added"] == 1
    assert second["pending_added"] == 0
    assert len(store.load()["pending"]) == 1
