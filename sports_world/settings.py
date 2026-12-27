from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    telegram_bot_token: str
    telegram_chat_id: str
    publish_enabled: bool
    min_publish_score: int
    max_article_age_hours: int
    request_timeout_seconds: float

    @classmethod
    def from_env(cls) -> "Settings":
        score = int(os.getenv("MIN_PUBLISH_SCORE", "40"))
        age = int(os.getenv("MAX_ARTICLE_AGE_HOURS", "18"))
        timeout = float(os.getenv("REQUEST_TIMEOUT_SECONDS", "25"))
        if not 0 <= score <= 100 or age <= 0 or timeout <= 0:
            raise ValueError("Invalid score, age, or timeout configuration")
        return cls(
            telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
            telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "@donyaye_varzesh24").strip(),
            publish_enabled=as_bool(os.getenv("PUBLISH_ENABLED"), False),
            min_publish_score=score,
            max_article_age_hours=age,
            request_timeout_seconds=timeout,
        )
