from __future__ import annotations

import io
import random

from PIL import Image

from sports_world.media import _is_usable_image, image_matches_story
from sports_world.collector import _entry_image_url


def make_image(width: int, height: int) -> bytes:
    rng = random.Random(42)
    image = Image.new("RGB", (width, height))
    image.putdata([
        (rng.randrange(256), rng.randrange(256), rng.randrange(256))
        for _ in range(width * height)
    ])
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=88)
    return output.getvalue()


def test_accepts_large_valid_landscape_image():
    image = make_image(1280, 720)

    assert _is_usable_image(image, "image/jpeg") is True


def test_rejects_small_low_resolution_image():
    image = make_image(320, 180)

    assert _is_usable_image(image, "image/jpeg") is False


def test_rejects_non_image_payload_and_mismatched_content_type():
    image = make_image(1280, 720)

    assert _is_usable_image(image, "text/html") is False
    assert _is_usable_image(b"not an image" * 3000, "image/jpeg") is False


def test_image_is_accepted_only_when_descriptive_metadata_matches_story():
    assert image_matches_story(
        "قهرمانی تاریخی تیم ملی والیبال",
        "قهرمانی تاریخی تیم ملی والیبال در مسابقات آسیایی",
    )
    assert not image_matches_story(
        "قهرمانی تاریخی تیم ملی والیبال",
        "تصویر آرشیوی ساختمان و لوگوی رسانه",
    )
    assert not image_matches_story(
        "قهرمانی تاریخی تیم ملی والیبال",
        "",
    )


def test_rss_image_selection_prefers_largest_item_attached_image():
    entry = {
        "media_content": [
            {"url": "https://cdn.example.com/thumb.jpg", "type": "image/jpeg", "width": "320", "height": "180"},
            {"url": "https://cdn.example.com/large.jpg", "type": "image/jpeg", "width": "1280", "height": "720", "title": "قهرمانی تاریخی تیم ملی والیبال"},
        ],
        "media_thumbnail": [{"url": "https://cdn.example.com/small.jpg"}],
    }

    assert _entry_image_url(entry) == "https://cdn.example.com/large.jpg"
