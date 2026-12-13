"""Свой канал проекта (полезный канал).

Канал подключает админ командой /channel прямо из бота (или ROAD_CHANNEL в .env).
Бот публикует в канал:
- посты админа (/news) и статус рейса в Хорог (/flight) — после предпросмотра;
- вечернюю сводку новых объявлений в 19:00, если за день они были (/digest off — выключить);
- статус тракта: пост при изменении на участке и утреннюю сводку в 07:00, если были отчёты.
Подписчики сами подписались на канал; личных массовых рассылок бот не делает.
"""

import asyncio
import logging
from datetime import timedelta
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .backup import seconds_until
from .board import CATEGORY_EMOJI, count_new_listings, get_setting, new_listings
from .i18n import t
from .models import RoadReport
from .places import ROAD_EMOJI
from .roadmap import map_lines
from .services import count_upcoming_trips, is_stale, latest_reports
from .timeutil import local_now
from .ui import fmt_price

log = logging.getLogger(__name__)
SUMMARY_HOUR = 7  # 07:00 по Душанбе, до выезда утренних машин
DIGEST_HOUR = 19  # вечером, когда люди листают телефон
DIGEST_ITEMS = 8


async def channel_id(session: AsyncSession, fallback: str | None) -> str | None:
    """Канал из настроек (команда /channel) или из .env."""
    return await get_setting(session, "channel") or fallback


async def link_kb(bot: Bot, text: str, start: str) -> InlineKeyboardMarkup:
    """В канале кнопки приложения не работают — ведём в бот, он откроет приложение."""
    me = await bot.me()
    url = f"https://t.me/{me.username}?start={start}"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=text, url=url)]])


async def open_bot_kb(bot: Bot, lang: str) -> InlineKeyboardMarkup:
    return await link_kb(bot, t(lang, "ch.btn"), "road")


async def open_app_kb(bot: Bot, lang: str) -> InlineKeyboardMarkup:
    return await link_kb(bot, t(lang, "ch.open_app"), "app")


def update_text(lang: str, r: RoadReport) -> str:
    lines = [t(lang, "ch.update", emoji=ROAD_EMOJI[r.status], seg=t(lang, f"seg.{r.segment}"),
               status=t(lang, f"road.word.{r.status}"))]
    if r.comment:
        lines.append(escape(r.comment))
    lines.append(t(lang, "ch.time", time=r.created_at.strftime("%H:%M")))
    return "\n".join(lines)


async def post_update(bot: Bot, channel: str, lang: str, r: RoadReport) -> bool:
    try:
        markup = await open_bot_kb(bot, lang)
        if r.photo_file_id:
            await bot.send_photo(channel, r.photo_file_id, caption=update_text(lang, r), reply_markup=markup)
        else:
            await bot.send_message(channel, update_text(lang, r), reply_markup=markup)
        return True
    except TelegramAPIError as e:
        log.warning("channel post failed channel=%s segment=%s: %s", channel, r.segment, e)
        return False


async def summary_text(session: AsyncSession, lang: str) -> str | None:
    """Утренняя сводка; None — если свежих отчётов нет и постить нечего."""
    now = local_now()
    latest = await latest_reports(session)
    if not any(not is_stale(r, now) for r in latest.values()):
        return None
    head = t(lang, "ch.summary", date=now.strftime("%d.%m"))
    return "\n".join([head, "", *map_lines(lang, latest, now)])


async def post_summary(bot: Bot, channel: str, lang: str, session: AsyncSession) -> str:
    """'ok' | 'empty' | 'error'."""
    text = await summary_text(session, lang)
    if text is None:
        return "empty"
    try:
        await bot.send_message(channel, text, reply_markup=await open_bot_kb(bot, lang))
        return "ok"
    except TelegramAPIError as e:
        log.warning("channel summary failed channel=%s: %s", channel, e)
        return "error"


async def summary_loop(bot: Bot, fallback: str | None, lang: str, sessionmaker: async_sessionmaker) -> None:
    while True:
        await asyncio.sleep(seconds_until(SUMMARY_HOUR))
        try:
            async with sessionmaker() as session:
                channel = await channel_id(session, fallback)
                if channel:
                    await post_summary(bot, channel, lang, session)
        except Exception:  # сводка не должна ронять бота
            log.exception("channel summary loop failed")


# ---------- сводка объявлений ----------

async def digest_text(session: AsyncSession, lang: str, now) -> str | None:
    """Новые объявления за сутки и сколько поездок впереди. None — если объявлений не было."""
    since = now - timedelta(days=1)
    items = await new_listings(session, since, now, DIGEST_ITEMS)
    if not items:
        return None
    total = await count_new_listings(session, since, now)
    lines = [t(lang, "ch.digest", n=total), ""]
    for x in items:
        price = t(lang, "ch.price_free") if x.price is None else fmt_price(lang, x.price, x.currency)
        lines.append(f"{CATEGORY_EMOJI[x.category]} {escape(x.title)} · {t(lang, f'place.{x.place}')} · {price}")
    if total > len(items):
        lines.append(t(lang, "ch.digest_more", n=total - len(items)))
    trips = await count_upcoming_trips(session, now)
    if trips:
        lines += ["", t(lang, "ch.digest_trips", n=trips)]
    return "\n".join(lines)


async def post_digest(bot: Bot, channel: str, lang: str, session: AsyncSession) -> str:
    """'ok' | 'empty' | 'error'."""
    text = await digest_text(session, lang, local_now())
    if text is None:
        return "empty"
    try:
        await bot.send_message(channel, text, reply_markup=await link_kb(bot, t(lang, "ch.open_board"), "board"))
        return "ok"
    except TelegramAPIError as e:
        log.warning("channel digest failed channel=%s: %s", channel, e)
        return "error"


async def digest_loop(bot: Bot, fallback: str | None, lang: str, sessionmaker: async_sessionmaker) -> None:
    while True:
        await asyncio.sleep(seconds_until(DIGEST_HOUR))
        try:
            async with sessionmaker() as session:
                channel = await channel_id(session, fallback)
                if channel and await get_setting(session, "digest") != "off":
                    await post_digest(bot, channel, lang, session)
        except Exception:  # сводка не должна ронять бота
            log.exception("channel digest loop failed")
