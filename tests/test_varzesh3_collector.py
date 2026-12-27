from datetime import datetime, timezone

from sports_world.collector import parse_varzesh3_listing


def test_varzesh3_listing_parser_extracts_persian_title_summary_and_relative_time():
    now = datetime(2026, 12, 27, 18, 0, tzinfo=timezone.utc)
    html = """
    <html><body>
      <div>۲۱ دقیقه پیش ۱۴</div>
      <a href="/news/2455002/sample-story">رنگ منچستر قرمز نیست، سبز و طلایی است! (عکس)</a>
      <p>هزاران نفر از هواداران منچستریونایتد اعتراض کردند.</p>
      <a href="/news/2455003/another-story">خبر دوم</a>
      <p>شرح خبر دوم</p>
    </body></html>
    """
    articles = parse_varzesh3_listing(html, now=now)

    assert len(articles) == 2
    assert articles[0].title == "رنگ منچستر قرمز نیست، سبز و طلایی است! (عکس)"
    assert articles[0].published_at == datetime(2026, 12, 27, 17, 39, tzinfo=timezone.utc)
    assert "هواداران" in articles[0].summary
    assert articles[0].url == "https://www.varzesh3.ir/news/2455002/sample-story"
    assert articles[0].source_name == "ورزش سه"


def test_varzesh3_listing_rejects_items_without_reliable_relative_time():
    html = """
    <a href="/news/2455002/sample-story">عنوان بدون تاریخ</a>
    <p>شرح خبر</p>
    """
    assert parse_varzesh3_listing(html, now=datetime(2026, 12, 27, tzinfo=timezone.utc)) == []
