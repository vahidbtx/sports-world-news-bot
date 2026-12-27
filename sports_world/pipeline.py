from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sports_world.collector import RSSCollector
from sports_world.classification import is_sports_article
from sports_world.dedup import is_duplicate, story_fingerprint
from sports_world.models import Article
from sports_world.scoring import score_article
from sports_world.settings import Settings
from sports_world.state import StateStore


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
        "fingerprint": story_fingerprint(article),
    }


async def run_cycle(
    settings: Settings,
    config_path: Path = Path("config/sources.json"),
    state_store: StateStore | None = None,
    collector: RSSCollector | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Collect and qualify candidate stories. This stage never publishes."""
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
    pending = state["pending"]
    pending_urls = {item.get("url") for item in pending if isinstance(item, dict)}
    seen_urls = set(state["published_urls"]) | pending_urls
    seen_fingerprints = set(state["published_fingerprints"]) | {
        item.get("fingerprint")
        for item in pending
        if isinstance(item, dict) and item.get("fingerprint")
    }
    rss = collector or RSSCollector(settings.request_timeout_seconds)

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
        "publishing": "disabled_in_collection_stage",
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
        feed_url = source.get("feed_url")
        if not isinstance(source_id, str) or not source_id.strip() or not isinstance(feed_url, str) or not feed_url.strip():
            diagnostics["invalid_source_entries"] += 1
            diagnostics["sources"][f"invalid_entry_{index}"] = {
                "status": "invalid_configuration",
                "error": "Enabled source requires non-empty string fields: id and feed_url",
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

                if is_duplicate(article, seen_urls, seen_fingerprints):
                    diagnostics["duplicates"] += 1
                    continue

                record = _article_record(article)
                pending.append(record)
                seen_urls.add(article.url)
                seen_fingerprints.add(record["fingerprint"])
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

    return diagnostics
