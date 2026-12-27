from __future__ import annotations

import httpx


class TelegramPublisher:
    def __init__(self, token: str, chat_id: str, timeout_seconds: float = 15.0) -> None:
        if not token:
            raise ValueError("TELEGRAM_BOT_TOKEN is required")
        self.base_url = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id
        self.timeout_seconds = timeout_seconds

    async def send_message(self, text: str) -> int:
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
