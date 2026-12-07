from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import all_variants, t
from ..models import Trip, User
from ..notify import notify
from ..places import PLACES
from ..services import (
    ServiceError, confirm_booking, count_driver_trips, reject_booking, request_booking, search_trips,
)
from ..timeutil import local_now
from ..ui import (
    btn, cancel_row, day_label, fmt_date, fmt_time, kb, numbers_kb, place, places_kb, trip_button_text,
    trip_card, user_link,
)
from .common import show

router = Router(name="search")
PAGE = 8


@router.message(F.text.in_(all_variants("btn.find_trip")))
async def start_search(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(t(lang, "fs.from"), reply_markup=places_kb(lang, "fs:f"))


@router.callback_query(F.data.startswith("fs:f:"))
async def got_from(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(s_from=p)
    await show(cb, t(lang, "fs.to"), places_kb(lang, "fs:t", exclude=p))


@router.callback_query(F.data.startswith("fs:t:"))
async def got_to(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(s_to=p)
    await show(cb, t(lang, "fs.when"), kb([
        [btn(t(lang, "btn.today"), "fs:w:0"), btn(t(lang, "btn.tomorrow"), "fs:w:1")],
        [btn(t(lang, "btn.days3"), "fs:w:3"), btn(t(lang, "btn.all"), "fs:w:a")],
        cancel_row(lang),
    ]))


@router.callback_query(F.data.startswith("fs:w:"))
async def got_when(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    await state.update_data(s_when=cb.data.split(":")[2])
    await show_list(cb, state, session, lang, 0)


@router.callback_query(F.data.startswith("fs:pg:"))
async def page(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    await show_list(cb, state, session, lang, int(cb.data.split(":")[2]))


async def show_list(cb: CallbackQuery, state: FSMContext, session: AsyncSession,
                    lang: str, offset: int) -> None:
    data = await state.get_data()
    if not {"s_from", "s_to", "s_when"} <= data.keys():
        return await cb.answer(t(lang, "stale_button"), show_alert=True)
    days = None if data["s_when"] == "a" else int(data["s_when"])
    trips = await search_trips(session, data["s_from"], data["s_to"], local_now(), days,
                               limit=PAGE + 1, offset=offset)
    await state.update_data(s_offset=offset)
    if not trips:
        return await show(cb, t(lang, "fs.empty"))
    rows = [[btn(trip_button_text(lang, tr), f"tr:{tr.id}")] for tr in trips[:PAGE]]
    if len(trips) > PAGE:
        rows.append([btn(t(lang, "btn.more"), f"fs:pg:{offset + PAGE}")])
    rows.append(cancel_row(lang))
    await show(cb, t(lang, "fs.list", frm=place(lang, data["s_from"]), to=place(lang, data["s_to"])),
               kb(rows))


@router.callback_query(F.data.startswith("tr:"))
async def trip_details(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    trip = await session.get(Trip, int(cb.data.split(":")[1]))
    if trip is None or trip.status != "active":
        return await cb.answer(t(lang, "bk.err.not_found"), show_alert=True)
    offset = (await state.get_data()).get("s_offset", 0)
    driver = await session.get(User, trip.driver_id)
    card = trip_card(lang, trip, driver_name=driver.name,
                     driver_trips=await count_driver_trips(session, driver.id))
    rows = [[btn(t(lang, "btn.book"), f"bk:{trip.id}")],
            [btn(t(lang, "btn.complain"), f"cm:trip:{trip.id}")],
            [btn(t(lang, "btn.back"), f"fs:pg:{offset}")]]
    await show(cb, card, kb(rows))


@router.callback_query(F.data.startswith("bk:"))
async def choose_seats(cb: CallbackQuery, session: AsyncSession, lang: str) -> None:
    trip = await session.get(Trip, int(cb.data.split(":")[1]))
    if trip is None or trip.status != "active" or trip.seats_free < 1:
        return await cb.answer(t(lang, "bk.err.no_seats"), show_alert=True)
    await show(cb, t(lang, "bk.seats"), numbers_kb(lang, f"bks:{trip.id}", min(trip.seats_free, 4)))


@router.callback_query(F.data.startswith("bks:"))
async def book(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    _, trip_id, seats = cb.data.split(":")
    try:
        booking, trip = await request_booking(session, int(trip_id), user.id, int(seats), local_now())
    except ServiceError as e:
        return await cb.answer(t(lang, f"bk.err.{e.code}"), show_alert=True)
    driver = await session.get(User, trip.driver_id)
    dl = driver.lang or "ru"
    await notify(
        bot, driver.id,
        t(dl, "bk.new_driver", who=user_link(user), seats=booking.seats,
          frm=place(dl, trip.from_place), to=place(dl, trip.to_place),
          date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at)),
        kb([[btn(t(dl, "btn.accept"), f"bka:{booking.id}"), btn(t(dl, "btn.reject"), f"bkr:{booking.id}")]]),
    )
    await show(cb, t(lang, "bk.sent") + "\n\n" + trip_card(lang, trip))


@router.callback_query(F.data.startswith("bka:"))
async def accept(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    try:
        booking, trip = await confirm_booking(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError as e:
        return await cb.answer(t(lang, f"bk.err.{e.code}"), show_alert=True)
    passenger = await session.get(User, booking.passenger_id)
    pl = passenger.lang or "ru"
    await notify(
        bot, passenger.id,
        t(pl, "bk.confirmed_passenger", frm=place(pl, trip.from_place), to=place(pl, trip.to_place),
          date=day_label(pl, trip.depart_at), time=fmt_time(trip.depart_at), car=escape(trip.car),
          phone=trip.phone, who=user_link(user)),
    )
    await show(cb, t(lang, "bk.confirmed_driver", who=user_link(passenger), seats=booking.seats,
                     left=trip.seats_free))


@router.callback_query(F.data.startswith("bkr:"))
async def reject(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    try:
        booking, trip = await reject_booking(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError as e:
        return await cb.answer(t(lang, f"bk.err.{e.code}"), show_alert=True)
    passenger = await session.get(User, booking.passenger_id)
    pl = passenger.lang or "ru"
    await notify(bot, passenger.id,
                 t(pl, "bk.rejected_passenger", frm=place(pl, trip.from_place),
                   to=place(pl, trip.to_place), date=fmt_date(trip.depart_at)))
    await show(cb, t(lang, "bk.rejected_driver"))
