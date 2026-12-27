from sports_world.classification import is_sports_article


def test_classifies_multiple_sports_without_relying_on_football_only():
    assert is_sports_article("تیم ملی والیبال ایران قهرمان شد")
    assert is_sports_article("مدال طلای کشتی‌گیر ایرانی در مسابقات جهانی")
    assert is_sports_article("رکورد جدید در رشته شنا ثبت شد")
    assert is_sports_article("قهرمانی تیم بسکتبال در لیگ برتر")


def test_rejects_non_sports_headlines_even_when_they_contain_generic_terms():
    assert not is_sports_article("تیم اقتصادی دولت جلسه برگزار کرد")
    assert not is_sports_article("رکورد جدید در بازار ارز ثبت شد")
    assert not is_sports_article("جلسه وزارتخانه برای بررسی بودجه برگزار شد")
    assert not is_sports_article("شناخت عوامل رشد اقتصادی در گزارش جدید")



def test_classifies_sports_reporting_without_explicit_sport_name():
    assert is_sports_article("رنگ منچستر قرمز نیست، سبز و طلایی است", "هواداران منچستریونایتد علیه مالکان باشگاه اعتراض کردند")
    assert is_sports_article("لمپارد: تفاوت کیفیت ما و چلسی را دیدید", "بازیکنان کاونتری در لیگ برتر")
    assert not is_sports_article("حداقل حقوق کارمندان در سال ۱۴۰۶ اعلام شد", "افزایش حقوق کارکنان و بازنشستگان در لایحه بودجه")
