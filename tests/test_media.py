from __future__ import annotations

import io
import random

from PIL import Image

from sports_world.media import _is_usable_image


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
