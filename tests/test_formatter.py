from datetime import datetime, timezone
from sports_world.formatter import format_post
from sports_world.models import Article


def test_persian_post_has_required_structure():
    article = Article("عنوان خبر", "https://example.com/news", "src", datetime.now(timezone.utc),
        summary="شرح خبر", source_name="منبع معتبر")
    rendered = format_post(article)
    assert rendered.startswith("🔔 عنوان خبر")
    assert "🔹 شرح خبر" in rendered
    assert "دنیای ورزش | @donyaye_varzesh24" in rendered
