from datetime import date, timedelta

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import all_variants, t
from ..models import Parcel, User
from ..notify import notify
from ..places import PARCEL_SIZES, PLACES
from ..services import (
    ServiceError, answer_offer, create_parcel, offer_parcel, parcels_on_route,
)
from ..timeutil import local_now
from ..ui import (
    TEXT_INPUT, btn, cancel_row, fmt_date, kb, parcel_card, place, places_kb, user_link,
)
from .common import show

router = Router(name="parcels")
PAGE = 8


class ParcelForm(StatesGroup):
    from_place = State()
    to_place = State()
    until = State()
    desc = State()
    size = State()


@router.message(F.text.in_(all_variants("btn.parcels")))
async def parcels_menu(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(t(lang, "pc.menu"), reply_markup=kb([
        [btn(t(lang, "btn.pc_send"), "pc:send")],
        [btn(t(lang, "btn.pc_browse"), "pc:browse")],
    ]))


# ---------- отправитель ----------

@router.callback_query(F.data == "pc:send")
async def send_start(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    await state.set_state(ParcelForm.from_place)
    await show(cb, t(lang, "tc.from"), places_kb(lang, "ps:f"))


@router.callback_query(ParcelForm.from_place, F.data.startswith("ps:f:"))
async def send_from(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(p_from=p)
    await state.set_state(ParcelForm.to_place)
    await show(cb, t(lang, "tc.to"), places_kb(lang, "ps:t", exclude=p))


@router.callback_query(ParcelForm.to_place, F.data.startswith("ps:t:"))
async def send_to(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(p_to=p)
    await state.set_state(ParcelForm.until)
    await show(cb, t(lang, "pc.until"), kb([
        [btn(t(lang, "btn.today"), "ps:u:0"), btn(t(lang, "btn.tomorrow"), "ps:u:1")],
        [btn(t(lang, "btn.days3"), "ps:u:3"), btn(t(lang, "btn.week"), "ps:u:7")],
        cancel_row(lang),
    ]))


@router.callback_query(ParcelForm.until, F.data.startswith("ps:u:"))
async def send_until(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    days = int(cb.data.split(":")[2])
    until = local_now().date() + timedelta(days=days)
    await state.update_data(p_until=until.isoformat())
    await state.set_state(ParcelForm.desc)
    await show(cb, t(lang, "pc.desc"), kb([cancel_row(lang)]))


@router.message(ParcelForm.desc, TEXT_INPUT)
async def send_desc(message: Message, state: FSMContext, lang: str) -> None:
    desc = message.text.strip()
    if not desc or len(desc) > 100:
        return await message.answer(t(lang, "pc.desc_bad"))
    await state.update_data(p_desc=desc)
    await state.set_state(ParcelForm.size)
    await message.answer(t(lang, "pc.size"), reply_markup=kb(
        [[btn(t(lang, f"size.{s}"), f"ps:z:{s}") for s in PARCEL_SIZES], cancel_row(lang)]))


@router.callback_query(ParcelForm.size, F.data.startswith("ps:z:"))
async def send_size(cb: CallbackQuery, state: FSMContext, session: AsyncSession,
                    user: User, lang: str) -> None:
    size = cb.data.split(":")[2]
    data = await state.get_data()
    await state.clear()
    if size not in PARCEL_SIZES or "p_desc" not in data:
        return await cb.answer(t(lang, "stale_button"), show_alert=True)
    parcel = await create_parcel(
        session, sender_id=user.id, from_place=data["p_from"], to_place=data["p_to"],
        until_date=date.fromisoformat(data["p_until"]), description=data["p_desc"], size=size,
    )
    await show(cb, t(lang, "pc.created") + "\n\n" + parcel_card(lang, parcel))


# ---------- водитель ----------

@router.callback_query(F.data == "pc:browse")
async def browse_start(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    await show(cb, t(lang, "fs.from"), places_kb(lang, "pb:f"))


@router.callback_query(F.data.startswith("pb:f:"))
async def browse_from(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(b_from=p)
    await show(cb, t(lang, "fs.to"), places_kb(lang, "pb:t", exclude=p))


@router.callback_query(F.data.startswith("pb:t:"))
async def browse_to(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    p = cb.data.split(":")[2]
    if p not in PLACES:
        return await cb.answer()
    await state.update_data(b_to=p)
    await browse_list(cb, state, session, lang, 0)


@router.callback_query(F.data.startswith("pb:r:"))
async def browse_route(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    _, _, frm, to = cb.data.split(":")
    if frm not in PLACES or to not in PLACES:
        return await cb.answer()
    await state.clear()
    await state.update_data(b_from=frm, b_to=to)
    await browse_list(cb, state, session, lang, 0)


@router.callback_query(F.data.startswith("pb:pg:"))
async def browse_page(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    await browse_list(cb, state, session, lang, int(cb.data.split(":")[2]))


async def browse_list(cb: CallbackQuery, state: FSMContext, session: AsyncSession,
                      lang: str, offset: int) -> None:
    data = await state.get_data()
    if not {"b_from", "b_to"} <= data.keys():
        return await cb.answer(t(lang, "stale_button"), show_alert=True)
    await state.update_data(b_offset=offset)
    parcels = await parcels_on_route(session, data["b_from"], data["b_to"], local_now().date(),
                                     limit=PAGE + 1, offset=offset)
    if not parcels:
        return await show(cb, t(lang, "pc.empty"))
    rows = []
    for p in parcels[:PAGE]:
        desc = p.description if len(p.description) <= 24 else p.description[:23] + "…"
        rows.append([btn(t(lang, "pc.btn", until=fmt_date(p.until_date),
                           size=t(lang, f"size.{p.size}"), desc=desc), f"pcd:{p.id}")])
    if len(parcels) > PAGE:
        rows.append([btn(t(lang, "btn.more"), f"pb:pg:{offset + PAGE}")])
    rows.append(cancel_row(lang))
    await show(cb, t(lang, "pc.list", frm=place(lang, data["b_from"]), to=place(lang, data["b_to"])),
               kb(rows))


@router.callback_query(F.data.startswith("pcd:"))
async def parcel_details(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str) -> None:
    parcel = await session.get(Parcel, int(cb.data.split(":")[1]))
    if parcel is None or parcel.status != "open":
        return await cb.answer(t(lang, "pc.err.closed"), show_alert=True)
    offset = (await state.get_data()).get("b_offset", 0)
    await show(cb, parcel_card(lang, parcel), kb([
        [btn(t(lang, "btn.take"), f"pct:{parcel.id}")],
        [btn(t(lang, "btn.complain"), f"cm:parcel:{parcel.id}")],
        [btn(t(lang, "btn.back"), f"pb:pg:{offset}")],
    ]))


@router.callback_query(F.data.startswith("pct:"))
async def take(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    try:
        offer, parcel = await offer_parcel(session, int(cb.data.split(":")[1]), user.id)
    except ServiceError as e:
        return await cb.answer(t(lang, f"pc.err.{e.code}"), show_alert=True)
    sender = await session.get(User, parcel.sender_id)
    sl = sender.lang or "ru"
    await notify(bot, sender.id,
                 t(sl, "pc.offer_new", who=user_link(user), card=parcel_card(sl, parcel)),
                 kb([[btn(t(sl, "btn.agree"), f"pco:{offer.id}:1"),
                      btn(t(sl, "btn.decline"), f"pco:{offer.id}:0")]]))
    await show(cb, t(lang, "pc.offer_sent"))


@router.callback_query(F.data.startswith("pco:"))
async def answer(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    _, offer_id, accept = cb.data.split(":")
    try:
        offer, parcel, others = await answer_offer(session, int(offer_id), user.id, accept == "1")
    except ServiceError as e:
        return await cb.answer(t(lang, f"pc.err.{e.code}"), show_alert=True)
    driver = await session.get(User, offer.driver_id)
    dl = driver.lang or "ru"
    for o in others:
        d = await session.get(User, o.driver_id)
        ol = d.lang or "ru"
        await notify(bot, d.id, t(ol, "pc.declined_driver", frm=place(ol, parcel.from_place),
                                  to=place(ol, parcel.to_place)))
    if accept == "1":
        phone = t(lang, "pc.phone_line", phone=driver.phone) if driver.phone else ""
        await notify(bot, driver.id, t(dl, "pc.accepted_driver", who=user_link(user),
                                       card=parcel_card(dl, parcel)))
        await show(cb, t(lang, "pc.accepted_sender", who=user_link(driver)) + phone)
    else:
        await notify(bot, driver.id, t(dl, "pc.declined_driver", frm=place(dl, parcel.from_place),
                                       to=place(dl, parcel.to_place)))
        await show(cb, t(lang, "pc.declined_sender"))
