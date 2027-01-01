from pathlib import Path


def test_all_telegram_send_endpoints_are_confined_to_the_guarded_transport():
    package_root = Path(__file__).resolve().parents[1] / "sports_world"
    transport = package_root / "telegram.py"
    forbidden_markers = (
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
        if "api.telegram.org" in text or any(marker in text for marker in forbidden_markers):
            violations.append(source.relative_to(package_root).as_posix())

    assert violations == [], (
        "Telegram send endpoints must remain inside sports_world/telegram.py "
        f"so the fixed template cannot be bypassed: {violations}"
    )


def test_guarded_transport_contains_all_supported_send_endpoints():
    source = (Path(__file__).resolve().parents[1] / "sports_world" / "telegram.py").read_text(
        encoding="utf-8"
    )
    assert "/sendMessage" in source
    assert "/sendPhoto" in source
