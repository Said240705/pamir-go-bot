"""Уведомления о бронях и поездках. Общие для бота и Mini App, чтобы люди получали одно и то же."""

from html import escape

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from .community import rating, take_alerts
from .i18n import t
from .links import app_kb
from .models import Booking, DriverProfile, Identity, Trip, User
from .notify import notify
from .services import full_name, short_name
from .ui import btn, day_label, fmt_date, fmt_price, fmt_time, kb, place, plural, user_link


def rating_text(lang: str, r) -> str:
    if r.avg is None:
        return t(lang, "rt.new")
    return t(lang, "rt.stars", avg=f"{r.avg:.1f}".replace(".", ","), n=plural(lang, r.count, "review"))


async def person(session: AsyncSession, user: User, *, full: bool) -> str:
    """Ссылка на человека: до подтверждения брони — «Имя Ф.», после — имя и фамилия."""
    identity = await session.get(Identity, user.id)
    shown = full_name(identity, user) if full else short_name(identity, user)
    link = f'<a href="tg://user?id={user.id}">{escape(shown)}</a>'
    if full and user.username:
        link += f" (@{escape(user.username)})"
    return link


async def booking_requested(bot: Bot, session: AsyncSession, passenger: User,
                            booking: Booking, trip: Trip) -> None:
    driver = await session.get(User, trip.driver_id)
    dl = driver.lang or "ru"
    who = await person(session, passenger, full=False)
    who += " · " + rating_text(dl, await rating(session, passenger.id, "passenger"))
    await notify(
        bot, driver.id,
        t(dl, "bk.new_driver", who=who, seats=booking.seats,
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
             phone=trip.phone, who=await person(session, driver, full=True))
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


async def trip_published(bot: Bot, session: AsyncSession, trip: Trip) -> int:
    """Подписчикам маршрута на эту дату — по одному сообщению. Возвращает, скольким отправили."""
    sent = 0
    for alert in await take_alerts(session, trip):
        u = await session.get(User, alert.user_id)
        if u is None or u.is_banned:
            continue
        lang = u.lang or "ru"
        text = t(lang, "al.found", frm=place(lang, trip.from_place), to=place(lang, trip.to_place),
                 date=day_label(lang, trip.depart_at), time=fmt_time(trip.depart_at),
                 price=fmt_price(lang, trip.price, trip.currency), seats=plural(lang, trip.seats_free, "seat"))
        if await notify(bot, u.id, text, app_kb(t(lang, "btn.open_trip"), trip=trip.id)):
            sent += 1
    return sent
