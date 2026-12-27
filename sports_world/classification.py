from __future__ import annotations

import re
import unicodedata


SPORTS_TERMS = {
    # Broad sports concepts and competitions
    "ورزش", "ورزشی", "ورزشکار", "ورزشکاران", "المپیک", "پارالمپیک",
    "مسابقات ورزشی", "قهرمان", "قهرمانی", "مدال", "رکورد جهانی",
    "لیگ برتر", "جام جهانی", "جام ملت", "فدراسیون ورزشی",
    # Football and futsal
    "فوتبال", "فوتسالی", "فوتسال", "لیگ قهرمانان", "لیگ یک", "لیگ برتر فوتبال",
    "تیم ملی فوتبال", "دروازه بان", "گلزن", "داور فوتبال", "مربی فوتبال",
    # Volleyball, basketball, handball
    "والیبال", "بسکتبال", "هندبال", "والیبال ساحلی",
    # Wrestling, weightlifting, martial arts and combat sports
    "کشتی", "وزنه برداری", "تکواندو", "جودو", "کاراته", "بوکس",
    "ووشو", "موی تای", "رزمی", "شمشیربازی", "پاراوزنه",
    # Racket sports
    "تنیس", "تنیس روی میز", "پینگ پنگ", "بدمینتون", "اسکواش",
    # Athletics and other Olympic sports
    "دوومیدانی", "شنا", "شیرجه", "واترپلو", "ژیمناستیک", "قایقرانی",
    "روئینگ", "کانو", "دوچرخه سواری", "سنگنوردی", "صخره نوردی",
    "تیراندازی", "تیر و کمان", "کمانداری", "سوارکاری", "اسکی",
    "اسنوبرد", "پاتیناژ", "هاکی", "گلف", "سه گانه",
    # Common sports reporting language and major club references
    "بازیکن", "بازیکنان", "مربی", "سرمربی", "هوادار", "هواداران",
    "لژیونر", "نقل و انتقالات", "مصدومیت", "مصدوم", "محروم",
    "کاپیتان", "فوتبالیست", "ورزشگاه", "گلزنی", "منچستریونایتد",
    "چلسی", "آرسنال", "رئال مادرید", "بایرن مونیخ", "لیورپول",
    "بارسلونا", "یوونتوس", "پرسپولیس", "استقلال", "سپاهان",
    "تراکتور", "ذوب آهن", "فولاد", "ملوان", "گل گهر",
    # Sports organizations and events
    "کمیته ملی المپیک", "وزارت ورزش", "فدراسیون فوتبال",
    "فدراسیون کشتی", "فدراسیون والیبال", "فدراسیون بسکتبال",
    "فدراسیون تکواندو", "فدراسیون دوومیدانی",
}


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).lower()
    value = value.replace("ي", "ی").replace("ك", "ک")
    value = value.replace("‌", " ")
    value = re.sub(r"[^\w\s]", " ", value, flags=re.UNICODE)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


_NORMALIZED_TERMS = tuple(_normalize(term) for term in SPORTS_TERMS)


def is_sports_article(title: str, summary: str = "") -> bool:
    """Conservative Persian sports-topic gate for mixed-category news feeds."""
    content = f" {_normalize(title)} {_normalize(summary)} "
    return any(f" {term} " in content for term in _NORMALIZED_TERMS)
