"""Разовые личные сообщения по расписанию: напоминание перед выездом и просьба оценить поездку.

Каждое уходит один раз (таблица notices) и только участникам конкретной поездки — не рассылка.
"""

import asyncio
import logging
from datetime import datetime

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .community import due_reminders, due_review_prompts, mark_once, quiet
from .i18n import t
from .links import app_button, app_url
from .models import Trip, User
from .notify import notify
from .timeutil import local_now
from .ui import btn, day_label, fmt_time, kb, place

log = logging.getLogger(__name__)
PERIOD = 600  # раз в 10 минут


def trip_words(lang: str, trip: Trip) -> dict:
    return {"frm": place(lang, trip.from_place), "to": place(lang, trip.to_place),
            "date": day_label(lang, trip.depart_at), "time": fmt_time(trip.depart_at)}


async def send_reminders(bot: Bot, session: AsyncSession, now: datetime) -> int:
    if quiet(now):
        return 0
    sent = 0
    for booking, trip in await due_reminders(session, now):
        if not await mark_once(session, "remind", booking.id, booking.passenger_id):
            continue
        u = await session.get(User, booking.passenger_id)
        lang = u.lang or "ru"
        markup = kb([[btn(t(lang, "btn.going"), f"rm:ok:{booking.id}"),
                      btn(t(lang, "btn.cancel_booking"), f"rm:no:{booking.id}")]])
        if await notify(bot, u.id, t(lang, "rm.text", phone=trip.phone, **trip_words(lang, trip)), markup):
            sent += 1
    return sent


async def send_review_prompts(bot: Bot, session: AsyncSession, now: datetime) -> int:
    """Пассажиру — по каждой брони, водителю — одно сообщение на поездку."""
    if quiet(now) or not app_url():
        return 0
    sent = 0
    for booking, trip in await due_review_prompts(session, now):
        targets = []
        if await mark_once(session, "rate", booking.id, booking.passenger_id):
            targets.append((booking.passenger_id, "rt.ask_passenger"))
        if await mark_once(session, "rate_trip", trip.id, trip.driver_id):
            targets.append((trip.driver_id, "rt.ask_driver"))
        for uid, key in targets:
            u = await session.get(User, uid)
            if u is None or u.is_banned:
                continue
            lang = u.lang or "ru"
            markup = kb([[app_button(t(lang, "btn.rate"), screen="reviews")]])
            if await notify(bot, uid, t(lang, key, **trip_words(lang, trip)), markup):
                sent += 1
    return sent


async def jobs_loop(bot: Bot, sessionmaker: async_sessionmaker) -> None:
    while True:
        try:
            async with sessionmaker() as session, session.begin():
                now = local_now()
                await send_reminders(bot, session, now)
                await send_review_prompts(bot, session, now)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 — цикл не должен останавливаться из-за одной ошибки
            log.exception("jobs_loop failed")
        await asyncio.sleep(PERIOD)



