"""Текст карты тракта: общий для бота и канала «Статус тракта»."""

from datetime import datetime
from html import escape

from .i18n import t
from .models import RoadReport
from .places import MAIN_ROUTE, MAIN_SEGMENTS, NODATA_EMOJI, OTHER_SEGMENTS, ROAD_EMOJI, ROUTE_ICONS, STALE_EMOJI
from .services import is_stale
from .ui import ago


def segment_state(lang: str, r: RoadReport | None, now: datetime) -> tuple[str, str]:
    """(эмодзи, короткий текст) для участка."""
    if r is None:
        return NODATA_EMOJI, t(lang, "road.nodata")
    if is_stale(r, now):
        return STALE_EMOJI, t(lang, "road.stale")
    text = f"{t(lang, f'road.word.{r.status}')} · {ago(lang, r.created_at, now)}"
    if r.comment:
        comment = r.comment if len(r.comment) <= 32 else r.comment[:31] + "…"
        text += f" · {escape(comment)}"
    return ROAD_EMOJI[r.status], text


def map_lines(lang: str, latest: dict[str, RoadReport], now: datetime) -> list[str]:
    """Вертикальная схема основного тракта + остальные направления."""
    lines = []
    for i, p in enumerate(MAIN_ROUTE):
        lines.append(f"{ROUTE_ICONS.get(p, '🏘')} <b>{t(lang, f'place.{p}')}</b>")
        if i < len(MAIN_SEGMENTS):
            emoji, text = segment_state(lang, latest.get(MAIN_SEGMENTS[i]), now)
            lines.append(f"   ┃ {emoji} {text}")
    lines += ["", t(lang, "road.others")]
    for seg in OTHER_SEGMENTS:
        emoji, text = segment_state(lang, latest.get(seg), now)
        lines.append(t(lang, "road.line", emoji=emoji, seg=t(lang, f"seg.{seg}"), when=text))
    return lines

