from __future__ import annotations

import re

import httpx

 
APPROVED_CHAT_ID = "@donyaye_varzesh24"
APPROVED_FOOTER = "⚽ دنیای ورزش | @donyaye_varzesh24"


def validate_post_template(text: str) -> str:
    """Fail closed unless every outbound sports post uses the permanent Telegram layout."""
    parts = str(text or "").split("\n\n")
    if len(parts) < 2 or any(not part.strip() for part in parts):
        raise ValueError("Post must contain a title and the channel signature.")
    match = re.fullmatch(r"<blockquote><b>🔴 (.+)</b></blockquote>", parts[0], re.DOTALL)
    if not match or not match.group(1).strip():
        raise ValueError("Title must be bold inside a native Telegram Blockquote and start with 🔴.")
    title = match.group(1).strip()
    if "\n" in title:
        raise ValueError("Post title must remain on a single line.")
    if title.startswith(("«", "“", '"', "'")) or title.endswith(("»", "”", '"', "'")):
        raise ValueError("Title must not be wrapped in textual quotation marks.")
    if parts[-1] != APPROVED_FOOTER:
        raise ValueError("Post must end with the approved Sports World signature.")
    if any("\n" in part or not part.startswith("🔹 ") or len(part) <= 2 for part in parts[1:-1]):
        raise ValueError("Every body paragraph must start with 🔹.")
    if any("<" in part or ">" in part for part in parts[1:]):
        raise ValueError("Unexpected HTML markup outside the title Blockquote.")
    normalized_title = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", title)).casefold()
    if any(
        re.sub(r"\s+", " ", part[2:]).casefold().startswith(normalized_title)
        for part in parts[1:-1]
    ):
        raise ValueError("Headline must not be repeated at the start of the body.")
    return text


class TelegramPublisher:
    def __init__(self, token: str, chat_id: str, timeout_seconds: float = 15.0) -> None:
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        if chat_id != APPROVED_CHAT_ID:
            raise ValueError("Telegram destination does not match the fixed Sports World channel.")
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id
        self.timeout_seconds = timeout_seconds

    def _validate_delivery(self, text: str) -> str:
        if self.chat_id != APPROVED_CHAT_ID:
            raise ValueError("Telegram destination changed from the fixed Sports World channel.")
        return validate_post_template(text)

    async def send_message(self, text: str) -> int:
        text = self._validate_delivery(text)
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
            response.raise_for_status()
            payload = response.json()
        if not payload.get("ok") or "result" not in payload:
            raise RuntimeError(f"Telegram API error: {payload.get('description', 'unknown')}")
        return int(payload["result"]["message_id"])
    async def send_photo(self, photo: bytes, caption: str) -> int:
        caption = self._validate_delivery(caption)
        if not photo:
            raise ValueError("Photo payload cannot be empty")
        if len(caption) > 1024:
            raise ValueError("Telegram photo caption exceeds the 1024-character limit")
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{self.base_url}/sendPhoto",
                data={
                    "chat_id": self.chat_id,
                    "caption": caption,
                    "parse_mode": "HTML",
                },
                files={"photo": ("sports-news.jpg", photo, "application/octet-stream")},
            )
            response.raise_for_status()
            payload = response.json()
        if not payload.get("ok") or "result" not in payload:
            raise RuntimeError(f"Telegram API error: {payload.get('description', 'unknown')}")
        return int(payload["result"]["message_id"])
