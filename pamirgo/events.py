"""Уведомления о бронях. Общие для бота и Mini App, чтобы водитель получал одно и то же."""

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from .i18n import t
from .models import Booking, Trip, User
from .notify import notify
from .ui import btn, fmt_date, fmt_time, kb, place, user_link


async def booking_requested(bot: Bot, session: AsyncSession, passenger: User,
                            booking: Booking, trip: Trip) -> None:
    driver = await session.get(User, trip.driver_id)
    dl = driver.lang or "ru"
    await notify(
        bot, driver.id,
        t(dl, "bk.new_driver", who=user_link(passenger), seats=booking.seats,
          frm=place(dl, trip.from_place), to=place(dl, trip.to_place),
          date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at)),
        kb([[btn(t(dl, "btn.accept"), f"bka:{booking.id}"), btn(t(dl, "btn.reject"), f"bkr:{booking.id}")]]),
    )


async def booking_cancelled(bot: Bot, session: AsyncSession, passenger: User,
                            booking: Booking, trip: Trip) -> None:
    driver = await session.get(User, trip.driver_id)
    dl = driver.lang or "ru"
    await notify(bot, driver.id, t(dl, "bk.cancelled_driver", who=user_link(passenger),
                                   frm=place(dl, trip.from_place), to=place(dl, trip.to_place),
                                   date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at),
                                   seats=booking.seats))
