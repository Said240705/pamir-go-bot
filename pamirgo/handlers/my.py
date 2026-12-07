from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import all_variants, t
from ..models import Booking, Parcel, Trip, User
from ..notify import notify
from ..services import (
    ServiceError, cancel_booking, cancel_trip, close_parcel, driver_trips, my_parcels,
    passenger_bookings, trip_bookings,
)
from ..timeutil import local_now
from ..ui import (
    btn, fmt_date, fmt_time, kb, parcel_card, place, trip_button_text, trip_card, user_link,
)
from .common import show

router = Router(name="my")


def my_menu_kb(lang: str):
    return kb([[btn(t(lang, "btn.my_trips"), "my:t")],
               [btn(t(lang, "btn.my_bookings"), "my:b")],
               [btn(t(lang, "btn.my_parcels"), "my:p")]])


def back(lang: str, data: str = "my"):
    return [btn(t(lang, "btn.back"), data)]


@router.message(F.text.in_(all_variants("btn.my")))
async def my_menu(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(t(lang, "my.menu"), reply_markup=my_menu_kb(lang))


@router.callback_query(F.data == "my")
async def my_menu_cb(cb: CallbackQuery, lang: str) -> None:
    await show(cb, t(lang, "my.menu"), my_menu_kb(lang))


# ---------- мои поездки (водитель) ----------

@router.callback_query(F.data == "my:t")
async def my_trips(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    trips = await driver_trips(session, user.id, local_now())
    if not trips:
        return await show(cb, t(lang, "my.no_trips"), kb([back(lang)]))
    rows = [[btn(f"{place(lang, tr.from_place)} → {place(lang, tr.to_place)} · "
                 + trip_button_text(lang, tr), f"myt:{tr.id}")] for tr in trips]
    await show(cb, t(lang, "btn.my_trips"), kb(rows + [back(lang)]))


@router.callback_query(F.data.startswith("myt:"))
async def my_trip(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    trip = await session.get(Trip, int(cb.data.split(":")[1]))
    if trip is None or trip.driver_id != user.id or trip.status != "active":
        return await cb.answer(t(lang, "bk.err.not_found"), show_alert=True)
    lines = [trip_card(lang, trip), ""]
    rows = []
    bookings = await trip_bookings(session, trip.id)
    if not bookings:
        lines.append(t(lang, "my.no_passengers"))
    else:
        lines.append(t(lang, "my.passengers"))
        for b, u in bookings:
            status = "✅" if b.status == "confirmed" else "⏳"
            lines.append(t(lang, "my.passenger_line", status=status, who=user_link(u), seats=b.seats))
            if b.status == "pending":
                rows.append([btn(f"{t(lang, 'btn.accept')} · {u.name[:20]}", f"bka:{b.id}"),
                             btn(t(lang, "btn.reject"), f"bkr:{b.id}")])
    rows.append([btn(t(lang, "btn.cancel_trip"), f"mytc:{trip.id}")])
    rows.append(back(lang, "my:t"))
    await show(cb, "\n".join(lines), kb(rows))


@router.callback_query(F.data.startswith("mytc:"))
async def my_trip_cancel_ask(cb: CallbackQuery, lang: str) -> None:
    trip_id = cb.data.split(":")[1]
    await show(cb, t(lang, "btn.cancel_trip") + "?", kb([
        [btn(t(lang, "btn.yes"), f"mytcy:{trip_id}"), btn(t(lang, "btn.no"), f"myt:{trip_id}")],
    ]))


@router.callback_query(F.data.startswith("mytcy:"))
async def my_trip_cancel(cb: CallbackQuery, session: AsyncSession, bot: Bot,
                         user: User, lang: str) -> None:
    try:
        trip, bookings = await cancel_trip(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError:
        return await cb.answer(t(lang, "bk.err.not_found"), show_alert=True)
    for b in bookings:
        p = await session.get(User, b.passenger_id)
        pl = p.lang or "ru"
        await notify(bot, p.id, t(pl, "trip.cancelled_passenger", frm=place(pl, trip.from_place),
                                  to=place(pl, trip.to_place), date=fmt_date(trip.depart_at),
                                  time=fmt_time(trip.depart_at)))
    await show(cb, t(lang, "trip.cancelled_ok"), kb([back(lang, "my:t")]))


# ---------- мои брони (пассажир) ----------

@router.callback_query(F.data == "my:b")
async def my_bookings(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    items = await passenger_bookings(session, user.id, local_now())
    if not items:
        return await show(cb, t(lang, "my.no_bookings"), kb([back(lang)]))
    rows = [[btn(("✅ " if b.status == "confirmed" else "⏳ ")
                 + f"{place(lang, tr.from_place)} → {place(lang, tr.to_place)} · "
                 + f"{fmt_date(tr.depart_at)} {fmt_time(tr.depart_at)}", f"myb:{b.id}")]
            for b, tr in items]
    await show(cb, t(lang, "btn.my_bookings"), kb(rows + [back(lang)]))


@router.callback_query(F.data.startswith("myb:"))
async def my_booking(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    b = await session.get(Booking, int(cb.data.split(":")[1]))
    if b is None or b.passenger_id != user.id or b.status not in ("pending", "confirmed"):
        return await cb.answer(t(lang, "bk.err.not_found"), show_alert=True)
    trip = await session.get(Trip, b.trip_id)
    text = t(lang, "my.booking", card=trip_card(lang, trip), seats=b.seats,
             status=t(lang, f"bk.status.{b.status}"))
    if b.status == "confirmed":
        text += "\n" + t(lang, "my.booking_phone", phone=trip.phone)
    rows = [[btn(t(lang, "btn.cancel_booking"), f"mybc:{b.id}")]]
    if b.status == "confirmed":
        rows.append([btn(t(lang, "btn.complain"), f"cm:trip:{trip.id}")])
    rows.append(back(lang, "my:b"))
    await show(cb, text, kb(rows))


@router.callback_query(F.data.startswith("mybc:"))
async def my_booking_cancel(cb: CallbackQuery, session: AsyncSession, bot: Bot,
                            user: User, lang: str) -> None:
    try:
        b, trip = await cancel_booking(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError:
        return await cb.answer(t(lang, "bk.err.already"), show_alert=True)
    driver = await session.get(User, trip.driver_id)
    dl = driver.lang or "ru"
    await notify(bot, driver.id, t(dl, "bk.cancelled_driver", who=user_link(user),
                                   frm=place(dl, trip.from_place), to=place(dl, trip.to_place),
                                   date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at),
                                   seats=b.seats))
    await show(cb, t(lang, "bk.cancelled_ok"), kb([back(lang, "my:b")]))


# ---------- мои посылки ----------

@router.callback_query(F.data == "my:p")
async def my_parcels_list(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    parcels = await my_parcels(session, user.id, local_now().date())
    if not parcels:
        return await show(cb, t(lang, "my.no_parcels"), kb([back(lang)]))
    rows = [[btn(f"{place(lang, p.from_place)} → {place(lang, p.to_place)} · {p.description[:20]}",
                 f"myp:{p.id}")] for p in parcels]
    await show(cb, t(lang, "btn.my_parcels"), kb(rows + [back(lang)]))


@router.callback_query(F.data.startswith("myp:"))
async def my_parcel(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    p = await session.get(Parcel, int(cb.data.split(":")[1]))
    if p is None or p.sender_id != user.id or p.status == "closed":
        return await cb.answer(t(lang, "pc.err.not_found"), show_alert=True)
    await show(cb, t(lang, "my.parcel", card=parcel_card(lang, p), status=t(lang, f"pc.status.{p.status}")),
               kb([[btn(t(lang, "btn.close_parcel"), f"mypc:{p.id}")], back(lang, "my:p")]))


@router.callback_query(F.data.startswith("mypc:"))
async def my_parcel_close(cb: CallbackQuery, session: AsyncSession, user: User, lang: str) -> None:
    try:
        await close_parcel(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError:
        return await cb.answer(t(lang, "pc.err.not_found"), show_alert=True)
    await show(cb, t(lang, "pc.closed"), kb([back(lang, "my:p")]))
