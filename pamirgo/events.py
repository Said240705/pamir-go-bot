"""Уведомления о бронях и поездках. Общие для бота и Mini App, чтобы люди получали одно и то же."""

from html import escape

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from .i18n import t
from .models import Booking, DriverProfile, Trip, User
from .notify import notify
from .ui import btn, day_label, fmt_date, fmt_time, kb, place, user_link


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


async def booking_confirmed(bot: Bot, session: AsyncSession, driver: User, booking: Booking, trip: Trip) -> None:
    passenger = await session.get(User, booking.passenger_id)
    pl = passenger.lang or "ru"
    text = t(pl, "bk.confirmed_passenger", frm=place(pl, trip.from_place), to=place(pl, trip.to_place),
             date=day_label(pl, trip.depart_at), time=fmt_time(trip.depart_at), car=escape(trip.car),
             phone=trip.phone, who=user_link(driver))
    profile = await session.get(DriverProfile, driver.id)
    if profile is not None:  # госномер — тоже только после подтверждения
        text += "\n" + t(pl, "bk.plate", plate=escape(profile.plate))
    await notify(bot, passenger.id, text)


async def booking_rejected(bot: Bot, session: AsyncSession, booking: Booking, trip: Trip) -> None:
    passenger = await session.get(User, booking.passenger_id)
    pl = passenger.lang or "ru"
    await notify(bot, passenger.id, t(pl, "bk.rejected_passenger", frm=place(pl, trip.from_place),
                                      to=place(pl, trip.to_place), date=fmt_date(trip.depart_at)))


async def trip_cancelled(bot: Bot, session: AsyncSession, trip: Trip, bookings: list[Booking]) -> None:
    for b in bookings:
        p = await session.get(User, b.passenger_id)
        pl = p.lang or "ru"
        await notify(bot, p.id, t(pl, "trip.cancelled_passenger", frm=place(pl, trip.from_place),
                                  to=place(pl, trip.to_place), date=fmt_date(trip.depart_at),
                                  time=fmt_time(trip.depart_at)))
