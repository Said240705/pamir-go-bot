import string
from datetime import date

from pamirgo.config import normalize_db_url
from pamirgo.handlers.trip_create import normalize_phone, parse_day, parse_time
from pamirgo.i18n import LANGUAGES, t
from pamirgo.places import COMPLAINT_REASONS, PARCEL_SIZES, PLACES, ROAD_STATUSES, SEGMENTS


def placeholders(s: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(s) if name}


def test_all_languages_have_same_keys_and_placeholders():
    base = LANGUAGES["ru"]
    for code, texts in LANGUAGES.items():
        assert texts.keys() == base.keys(), code
        for key in base:
            assert placeholders(texts[key]) == placeholders(base[key]), (code, key)


def test_reference_keys_exist():
    keys = LANGUAGES["ru"].keys()
    needed = [f"place.{p}" for p in PLACES] + [f"seg.{s}" for s in SEGMENTS]
    needed += [f"road.status.{s}" for s in ROAD_STATUSES] + [f"size.{s}" for s in PARCEL_SIZES]
    needed += [f"cm.r.{r}" for r in COMPLAINT_REASONS]
    assert not [k for k in needed if k not in keys]


def test_unknown_language_falls_back_to_russian():
    assert t("shughni", "btn.yes") == "Да"
    assert t("tg", "btn.yes") == "Ҳа"


def test_callback_data_fits_telegram_limit():
    longest = max(SEGMENTS, key=len)
    assert len(f"rn:s:{longest}".encode()) <= 64
    assert len(f"pb:r:{max(PLACES, key=len)}:{max(PLACES, key=len)}".encode()) <= 64


def test_parse_day():
    today = date(2026, 12, 7)
    assert parse_day("15.12", today) == date(2026, 12, 15)
    assert parse_day("3.1", today) == date(2027, 1, 3)  # январь — следующий год
    assert parse_day("31.02", today) is None
    assert parse_day("abc", today) is None


def test_parse_time():
    assert parse_time("05:30") == (5, 30)
    assert parse_time("7") == (7, 0)
    assert parse_time("25:00") is None


def test_normalize_phone():
    assert normalize_phone("+992 93 123-45-67") == "+992931234567"
    assert normalize_phone("hello") is None


def test_normalize_db_url():
    url, args = normalize_db_url("postgres://u:p@h:5432/db?sslmode=require")
    assert url == "postgresql+asyncpg://u:p@h:5432/db" and args == {"ssl": "require"}
    url, args = normalize_db_url("sqlite+aiosqlite:///data/bot.db")
    assert url == "sqlite+aiosqlite:///data/bot.db" and args == {}


def test_travel_hours():
    from pamirgo.places import travel_hours
    assert travel_hours("dushanbe", "khorog") == 14
    assert travel_hours("khorog", "dushanbe") == 14
    assert travel_hours("dushanbe", "murgab") == 21
    assert travel_hours("ishkashim", "murgab") == 10
    assert travel_hours("khorog", "khorog") is None


def test_plural_and_day_label():
    from datetime import datetime
    from pamirgo.ui import day_label, plural
    assert [plural("ru", n, "seat") for n in (1, 2, 5, 11, 21, 22)] == [
        "1 место", "2 места", "5 мест", "11 мест", "21 место", "22 места"]
    assert plural("tg", 5, "seat") == "5 ҷой"
    today = date(2026, 12, 7)  # понедельник
    assert day_label("ru", datetime(2026, 12, 7, 5), today) == "Сегодня"
    assert day_label("ru", datetime(2026, 12, 8, 5), today) == "Завтра"
    assert day_label("ru", datetime(2026, 12, 11, 5), today) == "Пт, 11.12"
    assert day_label("tg", datetime(2026, 12, 11, 5), today) == "Ҷм, 11.12"
