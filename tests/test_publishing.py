import asyncio
import json
from datetime import datetime, timedelta, timezone

from sports_world.models import Article
from sports_world.pipeline import run_cycle
from sports_world.settings import Settings
from sports_world.state import StateStore
from sports_world.dedup import story_fingerprint


class FakePublisher:
    def __init__(self, message_id=321, error=None):
        self.message_id = message_id
        self.error = error
        self.messages = []

    async def send_message(self, text):
        self.messages.append(text)
        if self.error is not None:
            raise self.error
        return self.message_id


class EmptyCollector:
    async def collect(self, source):
        return []


def make_settings(enabled):
    return Settings(
        telegram_bot_token="test-token",
        telegram_chat_id="@donyaye_varzesh24",
        publish_enabled=enabled,
        min_publish_score=60,
        max_article_age_hours=18,
        request_timeout_seconds=1,
    )


def make_article(now):
    return Article(
        title="قهرمانی تاریخی تیم ملی",
        url="https://example.com/sport/championship",
        source_id="trusted-sports",
        published_at=now - timedelta(minutes=10),
        summary="شرح کامل خبر ورزشی",
        category="sports",
        source_name="رسانه ورزشی",
        score=85,
    )


def write_empty_config(path):
    path.write_text(json.dumps({"sources": []}), encoding="utf-8")


def seed_pending(store, article, journal=None, launch_initialized=True):
    state = store.load()
    state["launch_initialized"] = launch_initialized
    state["pending"].append({
        "title": article.title,
        "url": article.url,
        "source_id": article.source_id,
        "source_name": article.source_name,
        "published_at": article.published_at.isoformat(),
        "summary": article.summary,
        "category": article.category,
        "score": article.score,
        "image_url": article.image_url,
        "image_context": article.image_context,
        "fingerprint": story_fingerprint(article),
    })
    if journal:
        state["send_journal"][article.url] = journal
    store.save(state)


def run(settings, config, store, publisher, now):
    return asyncio.run(run_cycle(
        settings,
        config_path=config,
        state_store=store,
        collector=EmptyCollector(),
        now=now,
        publisher=publisher,
    ))


def test_publish_disabled_keeps_pending_and_never_calls_telegram(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article)
    publisher = FakePublisher()

    result = run(make_settings(False), config, store, publisher, now)

    assert result["published"] == 0
    assert publisher.messages == []
    assert len(store.load()["pending"]) == 1


def test_successful_send_records_message_and_removes_pending(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article)
    publisher = FakePublisher(message_id=987)

    result = run(make_settings(True), config, store, publisher, now)

    saved = store.load()
    assert result["published"] == 1
    assert result["publish_uncertain"] == 0
    assert len(publisher.messages) == 1
    assert publisher.messages[0].startswith("<blockquote><b>🔴 قهرمانی تاریخی تیم ملی</b></blockquote>")
    assert "https://example.com" not in publisher.messages[0]
    assert saved["pending"] == []
    assert article.url in saved["published_urls"]
    assert saved["send_journal"][article.url]["status"] == "sent"
    assert saved["send_journal"][article.url]["telegram_message_id"] == 987
    assert saved["published_stories"][0]["title"] == article.title


def test_ambiguous_send_failure_is_quarantined_and_never_retried(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article)
    failed_publisher = FakePublisher(error=TimeoutError("network timeout"))

    first = run(make_settings(True), config, store, failed_publisher, now)
    second_publisher = FakePublisher()
    second = run(make_settings(True), config, store, second_publisher, now)

    saved = store.load()
    assert first["publish_uncertain"] == 1
    assert first["publishing"] == "stopped_after_uncertain_send"
    assert second_publisher.messages == []
    assert second["publish_skipped"] == 0
    assert saved["pending"] == []
    assert len(saved["uncertain"]) == 1
    assert saved["uncertain"][0]["url"] == article.url
    assert saved["send_journal"][article.url]["status"] == "uncertain"
    assert "network timeout" not in saved["send_journal"][article.url]["reason"]


def test_legacy_uncertain_pending_record_is_migrated_without_retry(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article, {"status": "uncertain", "reason": "legacy ambiguous result"})
    publisher = FakePublisher()

    result = run(make_settings(True), config, store, publisher, now)

    saved = store.load()
    assert publisher.messages == []
    assert result["publish_uncertain"] == 1
    assert saved["pending"] == []
    assert len(saved["uncertain"]) == 1
    assert saved["uncertain"][0]["url"] == article.url


def test_interrupted_sending_state_is_quarantined_on_recovery(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article, {"status": "sending"})
    publisher = FakePublisher()

    result = run(make_settings(True), config, store, publisher, now)

    assert publisher.messages == []
    assert result["publish_uncertain"] == 1
    saved = store.load()
    assert saved["pending"] == []
    assert len(saved["uncertain"]) == 1
    assert saved["send_journal"][article.url]["status"] == "uncertain"



def test_already_published_story_fingerprint_is_not_sent_again(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    seed_pending(store, article)
    state = store.load()
    state["published_fingerprints"].append(story_fingerprint(article))
    store.save(state)
    publisher = FakePublisher()

    result = run(make_settings(True), config, store, publisher, now)

    assert publisher.messages == []
    assert result["published"] == 0
    assert result["publish_skipped"] == 1
    saved = store.load()
    assert saved["pending"] == []
    assert saved["send_journal"][article.url]["status"] == "expired"


def test_first_live_cycle_holds_existing_backlog_and_only_publishes_new_items(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    backlog = make_article(now)
    seed_pending(store, backlog, launch_initialized=False)
    publisher = FakePublisher()

    result = run(make_settings(True), config, store, publisher, now)

    saved = store.load()
    assert result["launch_backlog_held"] == 1
    assert result["published"] == 0
    assert publisher.messages == []
    assert saved["pending"] == []
    assert len(saved["held_for_launch"]) == 1
    assert saved["held_for_launch"][0]["url"] == backlog.url
    assert saved["launch_initialized"] is True


def test_launch_backlog_is_not_reintroduced_as_a_new_duplicate(tmp_path):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    config.write_text(json.dumps({"sources": [{
        "id": "trusted-sports",
        "feed_url": "https://example.com/rss",
        "enabled": True,
        "trusted": True,
    }]}), encoding="utf-8")
    store = StateStore(tmp_path / "state.json")
    backlog = make_article(now)
    seed_pending(store, backlog, launch_initialized=False)

    class BacklogCollector:
        async def collect(self, source):
            return [make_article(now)]

    publisher = FakePublisher()
    result = asyncio.run(run_cycle(
        make_settings(True),
        config_path=config,
        state_store=store,
        collector=BacklogCollector(),
        now=now,
        publisher=publisher,
    ))

    saved = store.load()
    assert result["launch_backlog_held"] == 1
    assert result["pending_added"] == 0
    assert result["duplicates"] == 1
    assert publisher.messages == []
    assert len(saved["held_for_launch"]) == 1

class FakePhotoPublisher(FakePublisher):
    def __init__(self, message_id=654):
        super().__init__(message_id=message_id)
        self.photos = []

    async def send_photo(self, photo, caption):
        self.photos.append((photo, caption))
        return self.message_id


def test_validated_image_is_sent_with_caption_and_recorded_once(tmp_path, monkeypatch):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    article.image_url = "https://cdn.example.com/sports.jpg"
    article.image_context = "قهرمانی تاریخی تیم ملی"
    seed_pending(store, article)
    publisher = FakePhotoPublisher()

    async def fake_fetch(url, timeout):
        assert url == article.image_url
        return b"validated-jpeg-bytes"

    monkeypatch.setattr("sports_world.pipeline.fetch_quality_image", fake_fetch)

    result = run(make_settings(True), config, store, publisher, now)

    saved = store.load()
    assert result["published"] == 1
    assert result["published_with_image"] == 1
    assert result["published_text_only"] == 0
    assert len(publisher.photos) == 1
    assert publisher.photos[0][0] == b"validated-jpeg-bytes"
    assert publisher.photos[0][1].startswith("<blockquote><b>🔴 قهرمانی تاریخی تیم ملی</b></blockquote>")
    assert saved["pending"] == []
    assert saved["send_journal"][article.url]["telegram_message_id"] == 654



def test_semantically_unrelated_image_is_rejected_before_download(tmp_path, monkeypatch):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    article.image_url = "https://cdn.example.com/unrelated.jpg"
    article.image_context = "تصویر آرشیوی ورزشگاه و مسابقه فوتبال"
    seed_pending(store, article)
    publisher = FakePublisher()
    calls = []

    async def fetch_image(url, timeout):
        calls.append(url)
        return b"must-not-be-downloaded"

    monkeypatch.setattr("sports_world.pipeline.fetch_quality_image", fetch_image)

    result = run(make_settings(True), config, store, publisher, now)

    assert result["published"] == 1
    assert result["published_text_only"] == 1
    assert result["image_rejected_or_unavailable"] == 1
    assert calls == []
    assert len(publisher.messages) == 1


def test_missing_or_low_quality_image_falls_back_to_text_post(tmp_path, monkeypatch):
    now = datetime(2026, 12, 27, 18, tzinfo=timezone.utc)
    config = tmp_path / "sources.json"
    write_empty_config(config)
    store = StateStore(tmp_path / "state.json")
    article = make_article(now)
    article.image_url = "https://cdn.example.com/low-quality.jpg"
    seed_pending(store, article)
    publisher = FakePublisher()

    async def reject_image(url, timeout):
        return None

    monkeypatch.setattr("sports_world.pipeline.fetch_quality_image", reject_image)

    result = run(make_settings(True), config, store, publisher, now)

    assert result["published"] == 1
    assert result["published_text_only"] == 1
    assert result["image_rejected_or_unavailable"] == 1
    assert len(publisher.messages) == 1
    assert publisher.messages[0].startswith("<blockquote><b>🔴 قهرمانی تاریخی تیم ملی</b></blockquote>")
