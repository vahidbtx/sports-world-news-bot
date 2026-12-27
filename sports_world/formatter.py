from __future__ import annotations
from sports_world.models import Article


def format_post(article: Article) -> str:
    title = article.title.strip()
    summary = " ".join(article.summary.split()).strip() or "جزئیات بیشتر در پیوند منبع قابل مشاهده است."
    return (f"🔔 {title}\\n\\n🔹 {summary}\\n\\n🔹 منبع: {article.source_name}"
            f"\\n\\n🔔 دنیای ورزش | @donyaye_varzesh24\\n\\n🔗 {article.url}")
