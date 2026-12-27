from __future__ import annotations

from sports_world.models import Article


def format_post(article: Article) -> str:
    title = article.title.strip()
    summary = " ".join(article.summary.split()).strip()
    if not summary:
        summary = "جزئیات بیشتر در پیوند منبع قابل مشاهده است."
    return (
        f"🔔 {title}\n\n"
        f"🔹 {summary}\n\n"
        f"🔹 منبع: {article.source_name}\n\n"
        f"🔔 دنیای ورزش | @donyaye_varzesh24\n\n"
        f"🔗 {article.url}"
    )
