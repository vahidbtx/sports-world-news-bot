from __future__ import annotations

import asyncio
import io
import ipaddress
import socket
from urllib.parse import urlsplit

import httpx
from PIL import Image, UnidentifiedImageError


MAX_IMAGE_BYTES = 8 * 1024 * 1024
MIN_IMAGE_BYTES = 20 * 1024
MIN_WIDTH = 640
MIN_HEIGHT = 360
MAX_PIXELS = 40_000_000
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def image_matches_story(title: str, image_context: str) -> bool:
    """Fail closed unless image alt/caption metadata shares distinctive story terms."""
    import re
    import unicodedata

    def tokens(value: str) -> set[str]:
        value = unicodedata.normalize("NFKC", value or "").lower()
        value = value.replace("ي", "ی").replace("ك", "ک").replace("‌", " ")
        value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
        ignored = {
            "تیم", "ملی", "باشگاه", "ورزش", "ورزشی", "گزارش", "تصویر",
            "عکس", "خبر", "امروز", "دیروز", "در", "از", "به", "با",
            "برای", "و", "یک", "این", "آن", "شد", "کرد", "اعلام",
        }
        return {part for part in value.split() if len(part) >= 3 and part not in ignored and not part.isdigit()}

    headline = tokens(title)
    context = tokens(image_context)
    if not headline or not context:
        return False
    overlap = headline & context
    required = 2 if len(headline) >= 4 else 1
    return len(overlap) >= required


async def _public_https_url(url: str) -> bool:
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost":
            return False
        try:
            address = ipaddress.ip_address(host)
            return address.is_global
        except ValueError:
            if "." not in host:
                return False
        loop = asyncio.get_running_loop()
        records = await loop.getaddrinfo(
            host, parsed.port or 443, type=socket.SOCK_STREAM
        )
        return bool(records) and all(
            ipaddress.ip_address(record[4][0]).is_global for record in records
        )
    except (OSError, ValueError):
        return False


def _is_usable_image(data: bytes, content_type: str) -> bool:
    if not MIN_IMAGE_BYTES <= len(data) <= MAX_IMAGE_BYTES:
        return False
    if not content_type.lower().split(";", 1)[0].strip().startswith("image/"):
        return False
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in ALLOWED_FORMATS:
                return False
            width, height = image.size
            if width < MIN_WIDTH or height < MIN_HEIGHT:
                return False
            if width * height > MAX_PIXELS:
                return False
            ratio = width / height
            if ratio < 0.6 or ratio > 2.4:
                return False
            image.verify()
        return True
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return False


async def fetch_quality_image(url: str, timeout_seconds: float = 10.0) -> bytes | None:
    """Fetch only a sufficiently large, decodable image attached to the story."""
    if not url or not await _public_https_url(url):
        return None
    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds, connect=timeout_seconds),
            follow_redirects=False,
            headers={"User-Agent": "SportsWorldNewsBot/0.1"},
        ) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                if not await _public_https_url(str(response.url)):
                    return None
                content_type = response.headers.get("content-type", "")
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > MAX_IMAGE_BYTES:
                            return None
                    except ValueError:
                        return None
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > MAX_IMAGE_BYTES:
                        return None
                    chunks.append(chunk)
        data = b"".join(chunks)
        if _is_usable_image(data, content_type):
            with Image.open(io.BytesIO(data)) as image:
                output = io.BytesIO()
                image.convert("RGB").save(output, format="JPEG", quality=90, optimize=True)
                normalized = output.getvalue()
            return normalized if MIN_IMAGE_BYTES <= len(normalized) <= MAX_IMAGE_BYTES else None
    except (httpx.HTTPError, OSError, ValueError, asyncio.TimeoutError):
        return None
    return None
