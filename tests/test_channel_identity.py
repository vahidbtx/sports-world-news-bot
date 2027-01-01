import asyncio
from pathlib import Path

import pytest

from sports_world.telegram import TelegramPublisher, validate_post_template


VALID_POST = (
    "<blockquote><b>🔴 تیتر خبر</b></blockquote>\\n\\n"
    "🔹 پاراگراف اول خبر.\\n\\n"
    "🔹 پاراگراف دوم خبر.\\n\\n"
    "⚽ دنیای ورزش | @donyaye_varzesh24"
)


def test_publisher_rejects_any_destination_other_than_its_fixed_channel():
    with pytest.raises(ValueError):
        TelegramPublisher("token", "@another_channel")


def test_mutated_destination_is_rejected_before_network_io(monkeypatch):
    publisher = TelegramPublisher("token", "@donyaye_varzesh24")
    publisher.chat_id = "@another_channel"

    class ForbiddenClient:
        def __init__(self, *args, **kwargs):
            pytest.fail("Network client must not be created for a mismatched destination.")

    monkeypatch.setattr("sports_world.telegram.httpx.AsyncClient", ForbiddenClient)
    with pytest.raises(ValueError):
        asyncio.run(publisher.send_message(VALID_POST))


def test_actual_newline_between_body_paragraphs_is_required():
    malformed = VALID_POST.replace(
        "🔹 پاراگراف اول خبر.\\n\\n🔹 پاراگراف دوم خبر.",
        "🔹 پاراگراف اول خبر.\\n🔹 پاراگراف دوم خبر.",
    )
    with pytest.raises(ValueError):
        validate_post_template(malformed)


def test_no_publisher_module_can_bypass_the_guarded_telegram_transport():
    package_root = Path(__file__).resolve().parents[1] / "sports_world"
    transport = package_root / "telegram.py"
    forbidden_markers = (
        "api.telegram.org",
        "/sendMessage",
        "/sendPhoto",
        "/sendVideo",
        "/sendAnimation",
        "/sendDocument",
        "/sendMediaGroup",
    )
    violations = []
    for source in package_root.rglob("*.py"):
        if source == transport:
            continue
        text = source.read_text(encoding="utf-8")
        if any(marker in text for marker in forbidden_markers):
            violations.append(source.relative_to(package_root).as_posix())
    assert violations == [], f"Telegram transport bypass detected: {violations}"


def test_guarded_transport_owns_all_active_send_endpoints():
    source = (Path(__file__).resolve().parents[1] / "sports_world" / "telegram.py").read_text(
        encoding="utf-8"
    )
    assert "/sendMessage" in source
    assert "/sendPhoto" in source
