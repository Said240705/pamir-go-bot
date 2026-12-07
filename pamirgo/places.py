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
