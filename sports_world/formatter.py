from __future__ import annotations

from sports_world.models import Article


def format_post(article: Article) -> str:
    """Render a Persian sports-news post without exposing the source URL."""
    title = article.title.strip()
    summary = "\n\n".join(
        f"🔹 {paragraph.strip()}"
        for paragraph in article.summary.splitlines()
        if paragraph.strip()
    )
    if not summary:
        summary = "🔹 جزئیات تکمیلی این خبر در حال بررسی است."

    return (
        f"📰 {title}\n\n"
        f"{summary}\n\n"
        f"🔔 دنیای ورزش | @donyaye_varzesh24"
    )
