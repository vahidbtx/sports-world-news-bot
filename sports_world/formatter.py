from __future__ import annotations

import html
import re

from sports_world.models import Article


def _clean_summary(summary: str) -> list[str]:
    paragraphs: list[str] = []
    for raw_paragraph in summary.splitlines():
        paragraph = " ".join(raw_paragraph.split())
        if not paragraph:
            continue
        sentences = re.split(r"(?<=[.!؟])\s+", paragraph)
        unique_sentences: list[str] = []
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence and (not unique_sentences or sentence != unique_sentences[-1]):
                unique_sentences.append(sentence)
        cleaned = " ".join(unique_sentences)
        if cleaned and (not paragraphs or cleaned != paragraphs[-1]):
            paragraphs.append(cleaned)
    return paragraphs


def format_post(article: Article) -> str:
    """Render a Persian sports-news post with a bold Telegram Blockquote title."""
    clean_title = re.sub(r"\s*\+\s*تصویر\s*$", "", article.title.strip())
    clean_title = clean_title.strip().strip('«»"“”‘’')
    title = html.escape(clean_title)
    paragraphs = _clean_summary(article.summary)
    summary = "\n\n".join(
        f"🔹 {html.escape(paragraph)}" for paragraph in paragraphs
    )
    if not summary:
        summary = "🔹 جزئیات تکمیلی این خبر در حال بررسی است."

    return (
        f"<blockquote><b>🔴 {title}</b></blockquote>\n\n"
        f"{summary}\n\n"
        f"⚽ دنیای ورزش | @donyaye_varzesh24"
    )
