from __future__ import annotations
import json
from pathlib import Path
from sports_world.settings import Settings
from sports_world.state import StateStore


def main() -> None:
    settings = Settings.from_env()
    state = StateStore().load()
    config = json.loads(Path("config/sources.json").read_text(encoding="utf-8"))
    print(json.dumps({
        "mode": "publishing_enabled" if settings.publish_enabled else "safe_diagnostic_only",
        "configured_sources": len(config["sources"]),
        "published_url_count": len(state["published_urls"]),
        "pending_count": len(state["pending"]),
        "telegram_token_configured": bool(settings.telegram_bot_token),
        "channel": settings.telegram_chat_id,
        "note": "This bootstrap command sends no Telegram messages."
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
