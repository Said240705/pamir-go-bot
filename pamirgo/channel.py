"""Канал «Статус тракта».

Бот публикует в канал:
- короткий пост, когда обстановка на участке изменилась (не на каждый одинаковый отчёт);
- одну утреннюю сводку в 07:00 по Душанбе, если за сутки были отчёты.
Больше ничего: никаких рекламных и массовых рассылок.
"""

import asyncio
import logging
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .backup import seconds_until
from .i18n import t
from .models import RoadReport
from .places import ROAD_EMOJI
from .roadmap import map_lines
from .services import is_stale, latest_reports
from .timeutil import local_now

log = logging.getLogger(__name__)
SUMMARY_HOUR = 7  # 07:00 по Душанбе, до выезда утренних машин


async def open_bot_kb(bot: Bot, lang: str) -> InlineKeyboardMarkup:
    me = await bot.me()
    url = f"https://t.me/{me.username}?start=road"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "ch.btn"), url=url)]])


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


async def summary_loop(bot: Bot, channel: str, lang: str, sessionmaker: async_sessionmaker) -> None:
    while True:
        await asyncio.sleep(seconds_until(SUMMARY_HOUR))
        try:
            async with sessionmaker() as session:
                await post_summary(bot, channel, lang, session)
        except Exception:  # сводка не должна ронять бота
            log.exception("channel summary loop failed")
