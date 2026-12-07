from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import all_variants, t
from ..models import RoadReport, User
from ..places import NODATA_EMOJI, ROAD_EMOJI, ROAD_STATUSES, SEGMENTS, STALE_EMOJI
from ..services import ServiceError, add_report, is_stale, latest_reports, segment_reports
from ..timeutil import local_now
from ..ui import TEXT_INPUT, ago, btn, cancel_row, kb, report_status
from .common import show

router = Router(name="road")


class ReportForm(StatesGroup):
    segment = State()
    status = State()
    photo = State()
    comment = State()


async def overview(session: AsyncSession, lang: str):
    now = local_now()
    latest = await latest_reports(session)
    lines = [t(lang, "road.title"), ""]
    rows = []
    for seg in SEGMENTS:
        r = latest.get(seg)
        if r is None:
            emoji, when = NODATA_EMOJI, t(lang, "road.nodata")
        elif is_stale(r, now):
            emoji, when = STALE_EMOJI, t(lang, "road.stale")
        else:
            emoji, when = ROAD_EMOJI[r.status], ago(lang, r.created_at, now)
        name = t(lang, f"seg.{seg}")
        lines.append(t(lang, "road.line", emoji=emoji, seg=name, when=when))
        rows.append([btn(f"{emoji} {name}", f"rd:s:{seg}")])
    rows.append([btn(t(lang, "btn.report"), "rd:new")])
    return "\n".join(lines), kb(rows)


@router.message(F.text.in_(all_variants("btn.road")))
async def road(message: Message, state: FSMContext, session: AsyncSession, lang: str) -> None:
    await state.clear()
    text, markup = await overview(session, lang)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data == "rd")
async def road_cb(cb: CallbackQuery, session: AsyncSession, lang: str) -> None:
    text, markup = await overview(session, lang)
    await show(cb, text, markup)


@router.callback_query(F.data.startswith("rd:s:"))
async def segment(cb: CallbackQuery, session: AsyncSession, lang: str) -> None:
    seg = cb.data.split(":")[2]
    if seg not in SEGMENTS:
        return await cb.answer()
    now = local_now()
    reports = await segment_reports(session, seg)
    lines = [t(lang, "road.detail", seg=t(lang, f"seg.{seg}")), ""]
    photo_btns, complain_btns = [], []
    if not reports:
        lines.append(t(lang, "road.no_reports"))
    for i, r in enumerate(reports, 1):
        line = t(lang, "road.report_line", n=i, emoji=ROAD_EMOJI[r.status],
                 status=t(lang, f"road.status.{r.status}"), ago=ago(lang, r.created_at, now))
        if is_stale(r, now):
            line += t(lang, "road.stale_mark")
        if r.photo_file_id:
            line += " 📷"
            photo_btns.append(btn(f"📷 {i}", f"rd:ph:{r.id}"))
        lines.append(line)
        if r.comment:
            lines.append(f"   {escape(r.comment)}")
        complain_btns.append(btn(f"⚠️ {i}", f"cm:report:{r.id}"))
    rows = []
    if photo_btns:
        rows.append(photo_btns)
    if complain_btns:
        rows.append(complain_btns)
    rows.append([btn(t(lang, "btn.report"), f"rn:s:{seg}")])
    rows.append([btn(t(lang, "btn.back"), "rd")])
    await show(cb, "\n".join(lines), kb(rows))


@router.callback_query(F.data.startswith("rd:ph:"))
async def photo(cb: CallbackQuery, session: AsyncSession, lang: str) -> None:
    r = await session.get(RoadReport, int(cb.data.split(":")[2]))
    if r is None or r.is_deleted or not r.photo_file_id:
        return await cb.answer(t(lang, "road.photo_gone"), show_alert=True)
    await cb.answer()
    caption = t(lang, "road.photo_caption", seg=t(lang, f"seg.{r.segment}"),
                status=report_status(lang, r), ago=ago(lang, r.created_at, local_now()))
    await cb.message.answer_photo(r.photo_file_id, caption=caption)


# ---------- новый отчёт ----------

@router.callback_query(F.data == "rd:new")
async def new_report(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    await state.set_state(ReportForm.segment)
    rows = [[btn(t(lang, f"seg.{s}"), f"rn:s:{s}")] for s in SEGMENTS]
    await show(cb, t(lang, "road.choose_segment"), kb(rows + [cancel_row(lang)]))


@router.callback_query(F.data.startswith("rn:s:"))
async def report_segment(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    seg = cb.data.split(":")[2]
    if seg not in SEGMENTS:
        return await cb.answer()
    await state.set_state(ReportForm.status)
    await state.update_data(r_seg=seg)
    rows = [[btn(f"{ROAD_EMOJI[s]} {t(lang, f'road.status.{s}')}", f"rn:st:{s}")] for s in ROAD_STATUSES]
    await show(cb, t(lang, f"seg.{seg}") + "\n" + t(lang, "road.choose_status"), kb(rows + [cancel_row(lang)]))


def skip_kb(lang: str):
    return kb([[btn(t(lang, "btn.skip"), "rn:skip")], cancel_row(lang)])


@router.callback_query(ReportForm.status, F.data.startswith("rn:st:"))
async def report_status_cb(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    status = cb.data.split(":")[2]
    if status not in ROAD_STATUSES:
        return await cb.answer()
    await state.update_data(r_status=status)
    await state.set_state(ReportForm.photo)
    await show(cb, t(lang, "road.photo"), skip_kb(lang))


@router.message(ReportForm.photo, F.photo)
async def report_photo(message: Message, state: FSMContext, session: AsyncSession,
                       user: User, lang: str) -> None:
    # Берём размер около 640px, а не оригинал: экономим трафик тех, кто будет смотреть.
    sizes = sorted(message.photo, key=lambda p: p.width)
    chosen = next((p for p in sizes if p.width >= 640), sizes[-1])
    await state.update_data(r_photo=chosen.file_id)
    if message.caption:
        return await save_report(message, state, session, user, lang, message.caption)
    await state.set_state(ReportForm.comment)
    await message.answer(t(lang, "road.comment"), reply_markup=skip_kb(lang))


@router.callback_query(ReportForm.photo, F.data == "rn:skip")
async def skip_photo(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.set_state(ReportForm.comment)
    await show(cb, t(lang, "road.comment"), skip_kb(lang))


@router.message(ReportForm.comment, TEXT_INPUT)
async def report_comment(message: Message, state: FSMContext, session: AsyncSession,
                         user: User, lang: str) -> None:
    await save_report(message, state, session, user, lang, message.text)


@router.callback_query(ReportForm.comment, F.data == "rn:skip")
async def skip_comment(cb: CallbackQuery, state: FSMContext, session: AsyncSession,
                       user: User, lang: str) -> None:
    await save_report(cb, state, session, user, lang, None)


async def save_report(event: Message | CallbackQuery, state: FSMContext, session: AsyncSession,
                      user: User, lang: str, comment: str | None) -> None:
    data = await state.get_data()
    await state.clear()
    if "r_seg" not in data or "r_status" not in data:
        return await show(event, t(lang, "stale_button"))
    try:
        await add_report(session, user_id=user.id, segment=data["r_seg"], status=data["r_status"],
                         photo_file_id=data.get("r_photo"), comment=comment, now=local_now())
    except ServiceError:
        return await show(event, t(lang, "road.too_often"))
    text, markup = await overview(session, lang)
    await show(event, t(lang, "road.saved") + "\n\n" + text, markup)
