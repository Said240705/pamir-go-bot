import re
from datetime import date, datetime, timedelta

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery, KeyboardButton, Message, ReplyKeyboardMarkup,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ..events import trip_published
from ..i18n import all_variants, t
from ..models import Trip, User
from ..places import PLACES
from ..services import (
    MAX_SEATS, count_driver_trips, count_parcels_on_route, create_trip, get_account, verify_phone,
)
from ..timeutil import local_now
from ..ui import TEXT_INPUT, btn, cancel_row, kb, main_menu, numbers_kb, places_kb, trip_card, yes_no_kb
from .common import show

router = Router(name="trip_create")

TIMES = ["04:00", "05:00", "06:00", "07:00", "08:00", "10:00", "14:00", "18:00"]
MAX_DAYS_AHEAD = 60
PHONE_RE = re.compile(r"^\+?[\d\s\-()]{7,20}$")


class TripForm(StatesGroup):
    from_place = State()
    to_place = State()
    day = State()
    day_custom = State()
    time = State()
    time_custom = State()
    car = State()
    seats = State()
    price = State()
    parcels = State()
    phone = State()
    confirm = State()


def parse_day(text: str, today: date) -> date | None:
    m = re.fullmatch(r"\s*(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?\s*", text)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
    year = today.year if y is None else (int(y) + 2000 if len(y) == 2 else int(y))
    try:
        result = date(year, mo, d)
    except ValueError:
        return None
    if y is None and result < today:
        try:
            result = date(year + 1, mo, d)
        except ValueError:
            return None
    return result


def parse_time(text: str) -> tuple[int, int] | None:
    m = re.fullmatch(r"\s*(\d{1,2})[:.\s]?(\d{2})?\s*", text)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return None
    return h, mi


def normalize_phone(text: str) -> str | None:
    text = text.strip()
    if not PHONE_RE.fullmatch(text):
        return None
    digits = re.sub(r"\D", "", text)
    if len(digits) < 7:
        return None
    return ("+" if text.startswith("+") or len(digits) > 10 else "") + digits


@router.message(F.text.in_(all_variants("btn.create_trip")))
async def start_trip(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await state.set_state(TripForm.from_place)
    await message.answer(t(lang, "tc.from"), reply_markup=places_kb(lang, "tc:f"))


@router.callback_query(TripForm.from_place, F.data.startswith("tc:f:"))
async def got_from(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(from_place=p)
    await state.set_state(TripForm.to_place)
    await show(cb, t(lang, "tc.to"), places_kb(lang, "tc:t", exclude=p))


@router.callback_query(TripForm.to_place, F.data.startswith("tc:t:"))
async def got_to(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    data = await state.get_data()
    if p not in PLACES or p == data.get("from_place"):
        return await cb.answer(t(lang, "tc.same_place"), show_alert=True)
    await state.update_data(to_place=p)
    await state.set_state(TripForm.day)
    await show(cb, t(lang, "tc.date"), kb([
        [btn(t(lang, "btn.today"), "tc:d:0"), btn(t(lang, "btn.tomorrow"), "tc:d:1"),
         btn(t(lang, "btn.after_tomorrow"), "tc:d:2")],
        [btn(t(lang, "btn.other_date"), "tc:d:o")],
        cancel_row(lang),
    ]))


async def ask_time(event, state: FSMContext, lang: str) -> None:
    await state.set_state(TripForm.time)
    buttons = [btn(x, f"tc:h:{x}") for x in TIMES]
    markup = kb([buttons[:4], buttons[4:], [btn(t(lang, "btn.other_time"), "tc:h:o")],
                 cancel_row(lang)])
    await show(event, t(lang, "tc.time"), markup)


@router.callback_query(TripForm.day, F.data.startswith("tc:d:"))
async def got_day(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    v = cb.data.split(":")[2]
    if v == "o":
        await state.set_state(TripForm.day_custom)
        return await show(cb, t(lang, "tc.date_input"), kb([cancel_row(lang)]))
    day = local_now().date() + timedelta(days=int(v))
    await state.update_data(day=day.isoformat())
    await ask_time(cb, state, lang)


@router.message(TripForm.day_custom, TEXT_INPUT)
async def got_day_custom(message: Message, state: FSMContext, lang: str) -> None:
    today = local_now().date()
    day = parse_day(message.text, today)
    if day is None or day < today:
        return await message.answer(t(lang, "tc.date_bad"))
    if day > today + timedelta(days=MAX_DAYS_AHEAD):
        return await message.answer(t(lang, "tc.date_far"))
    await state.update_data(day=day.isoformat())
    await ask_time(message, state, lang)


async def set_time(event, state: FSMContext, lang: str, h: int, mi: int) -> None:
    data = await state.get_data()
    depart = datetime.combine(date.fromisoformat(data["day"]), datetime.min.time()).replace(hour=h, minute=mi)
    if depart < local_now():
        if isinstance(event, CallbackQuery):
            await event.answer(t(lang, "tc.time_past"), show_alert=True)
        else:
            await event.answer(t(lang, "tc.time_past"))
        return
    await state.update_data(depart_at=depart.isoformat())
    await state.set_state(TripForm.car)
    await show(event, t(lang, "tc.car"), kb([cancel_row(lang)]))


@router.callback_query(TripForm.time, F.data.startswith("tc:h:"))
async def got_time(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    v = cb.data[len("tc:h:"):]
    if v == "o":
        await state.set_state(TripForm.time_custom)
        return await show(cb, t(lang, "tc.time_input"), kb([cancel_row(lang)]))
    h, mi = map(int, v.split(":"))
    await set_time(cb, state, lang, h, mi)


@router.message(TripForm.time_custom, TEXT_INPUT)
async def got_time_custom(message: Message, state: FSMContext, lang: str) -> None:
    parsed = parse_time(message.text)
    if parsed is None:
        return await message.answer(t(lang, "tc.time_bad"))
    await set_time(message, state, lang, *parsed)


@router.message(TripForm.car, TEXT_INPUT)
async def got_car(message: Message, state: FSMContext, lang: str) -> None:
    car = message.text.strip()
    if not car or len(car) > 40:
        return await message.answer(t(lang, "tc.car_bad"))
    await state.update_data(car=car)
    await state.set_state(TripForm.seats)
    await message.answer(t(lang, "tc.seats"), reply_markup=numbers_kb(lang, "tc:s", MAX_SEATS - 1))


@router.callback_query(TripForm.seats, F.data.startswith("tc:s:"))
async def got_seats(cb: CallbackQuery, state: FSMContext, user: User, lang: str) -> None:
    await state.update_data(seats=int(cb.data.split(":")[2]))
    await state.set_state(TripForm.price)
    await show(cb, t(lang, "tc.price", cur=t(lang, f"cur.name.{user.currency}")), kb([cancel_row(lang)]))


@router.message(TripForm.price, TEXT_INPUT)
async def got_price(message: Message, state: FSMContext, lang: str) -> None:
    digits = re.sub(r"[\s.,]", "", message.text)
    if not digits.isdigit() or not 0 < int(digits) <= 1_000_000:
        return await message.answer(t(lang, "tc.price_bad"))
    await state.update_data(price=int(digits))
    await state.set_state(TripForm.parcels)
    await message.answer(t(lang, "tc.parcels"), reply_markup=yes_no_kb(lang, "tc:p"))


def phone_kb(lang: str, saved: str | None) -> ReplyKeyboardMarkup:
    rows = [[KeyboardButton(text=t(lang, "btn.send_phone"), request_contact=True)]]
    if saved:
        rows.append([KeyboardButton(text=saved)])
    rows.append([KeyboardButton(text=t(lang, "btn.cancel"))])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, one_time_keyboard=True)


@router.callback_query(TripForm.parcels, F.data.startswith("tc:p:"))
async def got_parcels(cb: CallbackQuery, state: FSMContext, user: User, lang: str) -> None:
    await state.update_data(parcels=cb.data.endswith(":1"))
    await state.set_state(TripForm.phone)
    await cb.answer()
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer(t(lang, "tc.phone"), reply_markup=phone_kb(lang, user.phone))


@router.message(TripForm.phone, F.text.in_(all_variants("btn.cancel")))
async def phone_cancel(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(t(lang, "cancelled"), reply_markup=main_menu(lang))


def preview_trip(data: dict, user: User) -> Trip:
    return Trip(
        from_place=data["from_place"], to_place=data["to_place"],
        depart_at=datetime.fromisoformat(data["depart_at"]), car=data["car"],
        seats_free=data["seats"], price=data["price"], currency=user.currency,
        takes_parcels=data["parcels"],
    )


@router.message(TripForm.phone, F.contact | TEXT_INPUT)
async def got_phone(message: Message, state: FSMContext, session: AsyncSession,
                    user: User, lang: str) -> None:
    if message.contact:
        if message.contact.user_id not in (None, message.from_user.id):
            return await message.answer(t(lang, "tc.phone_bad"))
        phone = normalize_phone(message.contact.phone_number)
    else:
        phone = normalize_phone(message.text)
    if phone is None:
        return await message.answer(t(lang, "tc.phone_bad"))
    if message.contact and message.contact.user_id == message.from_user.id:
        await verify_phone(session, user, phone)  # свой номер из Telegram — подтверждён
    else:
        account = await get_account(session, user.id)
        if account is None or not account.phone_verified:  # подтверждённый номер не затираем
            user.phone = phone
    await state.update_data(phone=phone)
    await state.set_state(TripForm.confirm)
    data = await state.get_data()
    # возвращаем главное меню вместо клавиатуры с телефоном
    await message.answer("👌", reply_markup=main_menu(lang))
    trips_before = await count_driver_trips(session, user.id)
    card = trip_card(lang, preview_trip(data, user), driver_name=user.name, driver_trips=trips_before + 1)
    await message.answer(
        t(lang, "tc.preview", card=card),
        reply_markup=kb([[btn(t(lang, "btn.publish"), "tc:pub")],
                         [btn(t(lang, "btn.restart"), "tc:re"), btn(t(lang, "btn.cancel"), "x")]]),
    )


@router.callback_query(TripForm.confirm, F.data == "tc:re")
async def restart(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    await state.set_state(TripForm.from_place)
    await show(cb, t(lang, "tc.from"), places_kb(lang, "tc:f"))


@router.callback_query(TripForm.confirm, F.data == "tc:pub")
async def publish(cb: CallbackQuery, state: FSMContext, session: AsyncSession,
                  user: User, lang: str) -> None:
    data = await state.get_data()
    await state.clear()
    trip = await create_trip(
        session, driver_id=user.id, from_place=data["from_place"], to_place=data["to_place"],
        depart_at=datetime.fromisoformat(data["depart_at"]), car=data["car"],
        seats=data["seats"], price=data["price"], currency=user.currency,
        takes_parcels=data["parcels"], phone=data["phone"],
    )
    await trip_published(cb.bot, session, trip)
    card = trip_card(lang, trip, driver_name=user.name,
                     driver_trips=await count_driver_trips(session, user.id))
    text = t(lang, "tc.published") + "\n\n" + card
    markup = None
    if trip.takes_parcels:
        n = await count_parcels_on_route(session, trip.from_place, trip.to_place, local_now().date())
        if n:
            text += "\n\n" + t(lang, "tc.parcels_hint", n=n)
            markup = kb([[btn(t(lang, "btn.show_parcels"), f"pb:r:{trip.from_place}:{trip.to_place}")]])
    await show(cb, text, markup)


@router.callback_query(StateFilter(TripForm), F.data.startswith("tc:"))
async def stale_step(cb: CallbackQuery, lang: str) -> None:
    await cb.answer(t(lang, "stale_button"))
