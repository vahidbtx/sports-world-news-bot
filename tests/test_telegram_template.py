import asyncio
import unittest
from unittest.mock import patch

from sports_world.telegram import TelegramPublisher, validate_post_template


VALID_POST = (
    "<blockquote><b>🔴 تیتر خبر</b></blockquote>\\n\\n"
    "🔹 پاراگراف اول خبر.\\n\\n"
    "🔹 پاراگراف دوم خبر.\\n\\n"
    "⚽ دنیای ورزش | @donyaye_varzesh24"
)


class TelegramTemplateBoundaryTests(unittest.TestCase):
    def test_accepts_the_permanent_template(self):
        self.assertEqual(validate_post_template(VALID_POST), VALID_POST)

    def test_rejects_legacy_title_layout(self):
        with self.assertRaises(ValueError):
            validate_post_template(
                "🔔 تیتر خبر\\n\\n🔹 متن خبر\\n\\n"
                "⚽ دنیای ورزش | @donyaye_varzesh24"
            )

    def test_rejects_title_without_native_bold_blockquote(self):
        with self.assertRaises(ValueError):
            validate_post_template(
                "<blockquote>🔴 تیتر خبر</blockquote>\\n\\n🔹 متن خبر\\n\\n"
                "⚽ دنیای ورزش | @donyaye_varzesh24"
            )

    def test_rejects_wrong_signature(self):
        with self.assertRaises(ValueError):
            validate_post_template(
                VALID_POST.replace(
                    "⚽ دنیای ورزش | @donyaye_varzesh24",
                    "🔔 اخبار پربازدید | @KHabar_Porbazdid",
                )
            )

    def test_rejects_body_without_paragraph_marker(self):
        with self.assertRaises(ValueError):
            validate_post_template(
                "<blockquote><b>🔴 تیتر خبر</b></blockquote>\\n\\n"
                "متن خبر\\n\\n⚽ دنیای ورزش | @donyaye_varzesh24"
            )

    def test_rejects_repeated_headline(self):
        with self.assertRaises(ValueError):
            validate_post_template(
                "<blockquote><b>🔴 تیتر خبر</b></blockquote>\\n\\n"
                "🔹 تیتر خبر و ادامه توضیحات\\n\\n"
                "⚽ دنیای ورزش | @donyaye_varzesh24"
            )

    def test_send_message_blocks_invalid_template_before_network(self):
        publisher = TelegramPublisher("token", "@channel")
        with patch("sports_world.telegram.httpx.AsyncClient") as client:
            with self.assertRaises(ValueError):
                asyncio.run(publisher.send_message("🔔 تیتر قدیمی"))
            client.assert_not_called()

    def test_send_photo_blocks_invalid_template_before_network(self):
        publisher = TelegramPublisher("token", "@channel")
        with patch("sports_world.telegram.httpx.AsyncClient") as client:
            with self.assertRaises(ValueError):
                asyncio.run(publisher.send_photo(b"image", "🔔 تیتر قدیمی"))
            client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
