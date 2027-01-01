from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

from sports_world.collector import CompositeCollector, RSSCollector
from sports_world.classification import is_sports_article
from sports_world.dedup import is_duplicate, story_fingerprint
from sports_world.formatter import format_post
from sports_world.models import Article
from sports_world.media import fetch_quality_image, image_matches_story
from sports_world.scoring import score_article
from sports_world.settings import Settings
from sports_world.state import StateStore
from sports_world.telegram import TelegramPublisher


class MessagePublisher(Protocol):
    async def send_message(self, text: str) -> int: ...


def _article_record(article: Article) -> dict[str, Any]:
    return {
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
    }


def _article_from_record(record: dict[str, Any]) -> Article:
    article = Article(
        title=str(record["title"]),
        url=str(record["url"]),
        source_id=str(record["source_id"]),
        published_at=datetime.fromisoformat(str(record["published_at"])),
        summary=str(record.get("summary", "")),
        category=str(record.get("category", "sports")),
        source_name=str(record.get("source_name", record.get("source_id", ""))),
        score=int(record.get("score", 0)),
        image_url=str(record.get("image_url", "")),
        image_context=str(record.get("image_context", "")),
    )
    return article


async def _publish_pending(
    settings: Settings,
    store: StateStore,
    state: dict[str, Any],
    diagnostics: dict[str, Any],
    publisher: MessagePublisher | None,
    now: datetime,
) -> None:
    diagnostics["publishing"] = "enabled"
    diagnostics["publish_attempted"] = 0
    diagnostics["published"] = 0
    diagnostics["publish_uncertain"] = 0
    diagnostics["publish_skipped"] = 0
    diagnostics["published_with_image"] = 0
    diagnostics["published_text_only"] = 0
    diagnostics["image_candidates"] = 0
    diagnostics["image_rejected_or_unavailable"] = 0

    if publisher is None:
        if not settings.telegram_bot_token or not settings.telegram_chat_id:
            raise ValueError("Publishing is enabled but Telegram credentials are missing")
        publisher = TelegramPublisher(
            settings.telegram_bot_token,
            settings.telegram_chat_id,
            settings.request_timeout_seconds,
        )

    # A previous run may have stopped after persisting "sending". The request
    # outcome cannot be inferred safely, so quarantine it instead of retrying.
    for record in list(state["pending"]):
        if not isinstance(record, dict):
            continue
        url = str(record.get("url", ""))
        journal = state["send_journal"].get(url, {})
        if journal.get("status") in {"sending", "uncertain"}:
            reason = (
                "Previous run ended while send outcome was unknown"
                if journal.get("status") == "sending"
                else str(journal.get("reason", "Previous send outcome remains uncertain"))
            )
            store.mark_uncertain(state, url, reason)
            diagnostics["publish_uncertain"] += 1

    for record in list(state["pending"]):
        if not isinstance(record, dict):
            diagnostics["publish_skipped"] += 1
            continue
        url = str(record.get("url", ""))
        journal = state["send_journal"].get(url, {})
        if journal.get("status") in {"sent", "uncertain"}:
            diagnostics["publish_skipped"] += 1
            continue
        fingerprint = str(record.get("fingerprint", ""))
        if not url:
            diagnostics["publish_skipped"] += 1
            continue
        if (
            url in set(state["published_urls"])
            or (fingerprint and fingerprint in set(state["published_fingerprints"]))
        ):
            store.mark_expired(state, url, "Story was already published")
            diagnostics["publish_skipped"] += 1
            continue

        try:
            article = _article_from_record(record)
        except (KeyError, TypeError, ValueError):
            diagnostics["publish_skipped"] += 1
            continue

        if is_duplicate(
            article,
            set(state["published_urls"]),
            set(state["published_fingerprints"]),
            state["published_stories"],
        ):
            store.mark_expired(state, article.url, "Story matches a previously published headline")
            diagnostics["publish_skipped"] += 1
            continue

        age = now - article.published_at
        if age < timedelta(minutes=-5) or age > timedelta(hours=settings.max_article_age_hours):
            store.mark_expired(state, article.url, "Article expired before publication")
            diagnostics["publish_skipped"] += 1
            continue
        if article.score < settings.min_publish_score:
            store.mark_expired(state, article.url, "Article no longer meets publication threshold")
            diagnostics["publish_skipped"] += 1
            continue

        post_text = format_post(article)
        image_bytes = None
        if article.image_url:
            diagnostics["image_candidates"] += 1
            if len(post_text) <= 1024 and image_matches_story(article.title, article.image_context):
                image_bytes = await fetch_quality_image(
                    article.image_url, settings.request_timeout_seconds
                )
            if image_bytes is None:
                diagnostics["image_rejected_or_unavailable"] += 1

        store.mark_sending(state, article)
        diagnostics["publish_attempted"] += 1
        try:
            send_photo = getattr(publisher, "send_photo", None)
            if image_bytes is not None and callable(send_photo):
                message_id = await send_photo(image_bytes, post_text)
                diagnostics["published_with_image"] += 1
            else:
                message_id = await publisher.send_message(post_text)
                diagnostics["published_text_only"] += 1
        except Exception as exc:
            # A timeout or transport failure can happen after Telegram accepted
            # the message. Never retry automatically: doing so can duplicate it.
            # Never persist exception text: HTTP client exceptions may contain
            # the Telegram request URL, which embeds the bot token.
            store.mark_uncertain(
                state,
                article.url,
                f"{type(exc).__name__}: Telegram send outcome requires manual reconciliation",
            )
            diagnostics["publish_uncertain"] += 1
            diagnostics["publishing"] = "stopped_after_uncertain_send"
            break

        store.record_sent(state, article, message_id)
        diagnostics["published"] += 1
        if state["pending"]:
            await asyncio.sleep(1.0)

    if diagnostics["publishing"] == "enabled":
        diagnostics["publishing"] = "completed"


async def run_cycle(
    settings: Settings,
    config_path: Path = Path("config/sources.json"),
    state_store: StateStore | None = None,
    collector: RSSCollector | None = None,
    now: datetime | None = None,
    publisher: MessagePublisher | None = None,
) -> dict[str, Any]:
    """Collect qualified sports stories and publish only when explicitly enabled."""
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        raise ValueError("Cycle time must be timezone-aware")
    clock = clock.astimezone(timezone.utc)

    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Source configuration must be a JSON object")
    sources = config.get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("config.sources must be a list")

    store = state_store or StateStore()
    state = store.load()
    launch_backlog_held = 0
    if (
        settings.publish_enabled
        and settings.telegram_bot_token
        and settings.telegram_chat_id
        and not state["launch_initialized"]
    ):
        launch_backlog_held = store.hold_pending_for_launch(state, clock)

    pending = state["pending"]
    held_for_launch = state["held_for_launch"]
    pending_urls = {item.get("url") for item in pending if isinstance(item, dict)}
    held_urls = {item.get("url") for item in held_for_launch if isinstance(item, dict)}
    seen_urls = set(state["published_urls"]) | pending_urls | held_urls
    seen_fingerprints = set(state["published_fingerprints"]) | {
        item.get("fingerprint")
        for item in [*pending, *held_for_launch]
        if isinstance(item, dict) and item.get("fingerprint")
    }
    seen_stories = list(state["published_stories"]) + [
        {"title": item.get("title", ""), "published_at": item.get("published_at", "")}
        for item in [*pending, *held_for_launch]
        if isinstance(item, dict)
    ]
    rss = collector or CompositeCollector(settings.request_timeout_seconds)

    diagnostics: dict[str, Any] = {
        "cycle_at": clock.isoformat(),
        "configured_sources": len(sources),
        "enabled_sources": 0,
        "invalid_source_entries": 0,
        "sources": {},
        "collected": 0,
        "eligible": 0,
        "duplicates": 0,
        "rejected_old_or_future": 0,
        "rejected_non_sports": 0,
        "rejected_below_score": 0,
        "pending_added": 0,
        "launch_backlog_held": launch_backlog_held,
        "held_for_launch_total": len(state["held_for_launch"]),
        "publishing": "disabled",
        "publish_attempted": 0,
        "published": 0,
        "publish_uncertain": 0,
        "publish_skipped": 0,
    }

    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            diagnostics["invalid_source_entries"] += 1
            diagnostics["sources"][f"invalid_entry_{index}"] = {
                "status": "invalid_configuration",
                "error": "Source entry must be a JSON object",
            }
            continue
        if source.get("enabled") is not True:
            continue

        source_id = source.get("id")
        collector_type = source.get("collector_type", "rss")
        endpoint = source.get("listing_url") if collector_type == "varzesh3_html" else source.get("feed_url")
        if (
            not isinstance(source_id, str)
            or not source_id.strip()
            or not isinstance(endpoint, str)
            or not endpoint.strip()
        ):
            diagnostics["invalid_source_entries"] += 1
            diagnostics["sources"][f"invalid_entry_{index}"] = {
                "status": "invalid_configuration",
                "error": "Enabled source requires id and the endpoint matching its collector type",
            }
            continue

        source_id = source_id.strip()
        diagnostics["enabled_sources"] += 1
        source_result = {"status": "ok", "collected": 0, "eligible": 0}
        try:
            articles = await rss.collect(source)
            source_result["collected"] = len(articles)
            diagnostics["collected"] += len(articles)
            for article in articles:
                if source.get("sports_only") is True and not is_sports_article(article.title, article.summary):
                    diagnostics["rejected_non_sports"] += 1
                    continue

                age = clock - article.published_at
                if age < timedelta(minutes=-5) or age > timedelta(hours=settings.max_article_age_hours):
                    diagnostics["rejected_old_or_future"] += 1
                    continue

                score_article(article, bool(source.get("trusted", False)), now=clock)
                if article.score < settings.min_publish_score:
                    diagnostics["rejected_below_score"] += 1
                    continue

                if is_duplicate(article, seen_urls, seen_fingerprints, seen_stories):
                    diagnostics["duplicates"] += 1
                    continue

                enrich = getattr(rss, "enrich_article", None)
                if callable(enrich):
                    await enrich(article)

                record = _article_record(article)
                pending.append(record)
                seen_urls.add(article.url)
                seen_fingerprints.add(record["fingerprint"])
                seen_stories.append({
                    "title": article.title,
                    "published_at": article.published_at.isoformat(),
                })
                source_result["eligible"] += 1
                diagnostics["eligible"] += 1
                diagnostics["pending_added"] += 1
        except Exception as exc:
            source_result["status"] = "error"
            source_result["error"] = f"{type(exc).__name__}: {exc}"[:500]
        diagnostics["sources"][source_id] = source_result

    if diagnostics["pending_added"]:
        store.save(state)

    if diagnostics["enabled_sources"] == 0:
        diagnostics["status"] = "blocked_no_enabled_sources"
    elif diagnostics["invalid_source_entries"] or any(
        item["status"] != "ok" for item in diagnostics["sources"].values()
    ):
        diagnostics["status"] = "completed_with_source_errors"
    else:
        diagnostics["status"] = "collection_completed"

    if settings.publish_enabled:
        await _publish_pending(settings, store, state, diagnostics, publisher, clock)

    return diagnostics
