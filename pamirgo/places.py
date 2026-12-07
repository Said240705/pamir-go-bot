"""Населённые пункты и участки Памирского тракта.

Названия переводятся через i18n: ключи place.<key> и seg.<key>.
"""

PLACES = [
    "dushanbe",
    "kulob",
    "kalaikhumb",
    "vanj",
    "rushan",
    "khorog",
    "shugnan",
    "roshtqala",
    "ishkashim",
    "murgab",
]

SEGMENTS = [
    "dushanbe_kulob",
    "kulob_kalaikhumb",
    "dushanbe_tavildara_kalaikhumb",
    "kalaikhumb_rushan",
    "rushan_khorog",
    "khorog_ishkashim",
    "khorog_roshtqala",
    "khorog_murgab",
]

ROAD_STATUSES = ["open", "hard", "closed"]
ROAD_EMOJI = {"open": "🟢", "hard": "🟡", "closed": "🔴"}
STALE_EMOJI = "⚪"
NODATA_EMOJI = "❔"

CURRENCIES = ["TJS", "RUB"]
PARCEL_SIZES = ["s", "m", "l"]
COMPLAINT_REASONS = ["no_show", "fraud", "rude", "spam", "other"]

# Основной тракт (южный, через Кулоб) — для «карты» статуса дороги.
MAIN_ROUTE = ["dushanbe", "kulob", "kalaikhumb", "rushan", "khorog"]
MAIN_SEGMENTS = ["dushanbe_kulob", "kulob_kalaikhumb", "kalaikhumb_rushan", "rushan_khorog"]
OTHER_SEGMENTS = [s for s in SEGMENTS if s not in MAIN_SEGMENTS]
ROUTE_ICONS = {"dushanbe": "🏙", "khorog": "🏔"}

# Примерное время в пути (часы) по тракту от Душанбе и по ответвлениям от Хорога.
# Только для подсказки «~N ч» в карточке поездки.
TRUNK_HOURS = {"dushanbe": 0, "kulob": 3, "kalaikhumb": 8, "vanj": 10, "rushan": 12, "khorog": 14}
FROM_KHOROG_HOURS = {"shugnan": 1, "roshtqala": 1, "ishkashim": 3, "murgab": 7}


def travel_hours(a: str, b: str) -> int | None:
    def pos(p: str) -> tuple[float, float] | None:
        # (точка на тракте, длина ответвления)
        if p in TRUNK_HOURS:
            return TRUNK_HOURS[p], 0
        if p in FROM_KHOROG_HOURS:
            return TRUNK_HOURS["khorog"], FROM_KHOROG_HOURS[p]
        return None

    pa, pb = pos(a), pos(b)
    if pa is None or pb is None or a == b:
        return None
    if pa[0] == pb[0]:  # оба в районе Хорога
        hours = pa[1] + pb[1] if a in FROM_KHOROG_HOURS and b in FROM_KHOROG_HOURS else abs(pa[1] - pb[1])
    else:
        hours = abs(pa[0] - pb[0]) + pa[1] + pb[1]
    return max(1, round(hours))
