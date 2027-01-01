from datetime import datetime, timezone

from sports_world.formatter import format_post
from sports_world.models import Article


def test_persian_post_uses_bold_quoted_newspaper_title_and_channel_signature():
    article = Article(
        "عنوان خبر",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="شرح خبر",
        source_name="منبع معتبر",
    )

    rendered = format_post(article)

    assert rendered.startswith("<blockquote><b>🔴 عنوان خبر</b></blockquote>")
    assert "🔹 شرح خبر" in rendered
    assert "⚽ دنیای ورزش | @donyaye_varzesh24" in rendered
    assert "🔔 دنیای ورزش" not in rendered


def test_title_has_no_textual_quote_marks_around_the_blockquote():
    article = Article(
        "«عنوان خبر»",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="شرح خبر",
    )

    rendered = format_post(article)

    assert rendered.startswith("<blockquote><b>🔴 عنوان خبر</b></blockquote>")


def test_post_does_not_expose_source_url_or_source_name():
    article = Article(
        "عنوان خبر",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="شرح خبر",
        source_name="منبع محرمانه",
    )

    rendered = format_post(article)

    assert "https://example.com/news" not in rendered
    assert "منبع محرمانه" not in rendered
    assert "🔗" not in rendered


def test_summary_paragraphs_are_separated_and_prefixed():
    article = Article(
        "عنوان خبر",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="پاراگراف اول\n\nپاراگراف دوم",
    )

    rendered = format_post(article)

    assert "🔹 پاراگراف اول\n\n🔹 پاراگراف دوم" in rendered


def test_repeated_summary_sentence_is_rendered_once():
    sentence = "مارکو باکیچ هنوز با مدیران پرسپولیس برای فسخ قرارداد به توافق نرسیده است."
    article = Article(
        "گره در فسخ قرارداد باکیچ با پرسپولیس",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary=f"{sentence} {sentence}",
    )

    rendered = format_post(article)

    assert rendered.count(sentence) == 1


def test_html_special_characters_are_escaped():
    article = Article(
        "خبر <ویژه> & مهم",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="نتیجه 5 < 6 و باشگاه A & B",
    )

    rendered = format_post(article)

    assert "<blockquote><b>🔴 خبر &lt;ویژه&gt; &amp; مهم</b></blockquote>" in rendered
    assert "5 &lt; 6" in rendered
    assert "A &amp; B" in rendered


def test_image_marker_is_never_added_to_the_headline():
    article = Article(
        "عنوان خبر + تصویر",
        "https://example.com/news",
        "src",
        datetime.now(timezone.utc),
        summary="شرح خبر",
    )

    rendered = format_post(article)

    assert "<blockquote><b>🔴 عنوان خبر</b></blockquote>" in rendered
    assert "+ تصویر" not in rendered
