from html import escape
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..backup import send_backup
from ..board_events import staff_ids
from ..board import CATEGORY_EMOJI
from ..channel import channel_id, post_summary
from ..i18n import t
from ..models import Complaint, Listing, Parcel, RoadReport, Trip, User
from ..notify import notify
from ..places import COMPLAINT_REASONS
from ..services import (
    ServiceError, add_complaint, open_complaints, resolve_complaint, resolve_target, set_ban, stats,
)
from ..timeutil import local_now
from ..ui import btn, cancel_row, kb, parcel_card, report_status, trip_card, user_link
from .common import show

router = Router(name="admin")
OBJECT_TYPES = {"trip", "parcel", "report", "listing"}


# ---------- жалоба от пользователя ----------

@router.callback_query(F.data.startswith("cm:"))
async def complain_start(cb: CallbackQuery, lang: str) -> None:
    _, obj_type, obj_id = cb.data.split(":")
    if obj_type not in OBJECT_TYPES:
        return await cb.answer()
    rows = [[btn(t(lang, f"cm.r.{r}"), f"cmr:{obj_type}:{obj_id}:{r}")] for r in COMPLAINT_REASONS]
    await show(cb, t(lang, "cm.reason"), kb(rows + [cancel_row(lang)]))


@router.callback_query(F.data.startswith("cmr:"))
async def complain_reason(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User,
                          lang: str, admin_ids: frozenset[int]) -> None:
    _, obj_type, obj_id, reason = cb.data.split(":")
    if obj_type not in OBJECT_TYPES or reason not in COMPLAINT_REASONS:
        return await cb.answer()
    try:
        c = await add_complaint(session, reporter_id=user.id, object_type=obj_type,
                                object_id=int(obj_id), reason=reason)
    except ServiceError as e:
        return await cb.answer(t(lang, f"cm.err.{e.code}"), show_alert=True)
    for admin_id in await staff_ids(session, admin_ids):
        admin = await session.get(User, admin_id)
        al = (admin and admin.lang) or "ru"
        text, markup = await complaint_message(session, c, al)
        await notify(bot, admin_id, text, markup)
    await show(cb, t(lang, "cm.sent"))


async def describe_object(session: AsyncSession, obj_type: str, obj_id: int, lang: str) -> str:
    obj, _ = await resolve_target(session, obj_type, obj_id)
    if obj is None:
        return "—"
    if isinstance(obj, Trip):
        return trip_card(lang, obj)
    if isinstance(obj, Parcel):
        return parcel_card(lang, obj)
    if isinstance(obj, Listing):
        price = "" if obj.price is None else f" · {obj.price} {t(lang, f'cur.{obj.currency}')}"
        return (f"{CATEGORY_EMOJI[obj.category]} <b>{escape(obj.title)}</b>{price}\n"
                f"{escape(obj.text[:300])}")
    if isinstance(obj, RoadReport):
        text = f"🛣 {t(lang, f'seg.{obj.segment}')}: {report_status(lang, obj)}"
        if obj.comment:
            text += f"\n{escape(obj.comment)}"
        if obj.photo_file_id:
            text += " 📷"
        return text
    return "—"


async def complaint_message(session: AsyncSession, c: Complaint, lang: str):
    reporter = await session.get(User, c.reporter_id)
    target = await session.get(User, c.target_user_id)
    text = t(lang, "adm.complaint", id=c.id,
             reporter=f"{user_link(reporter)} [{reporter.id}]",
             target=f"{user_link(target)} [{target.id}]",
             reason=t(lang, f"cm.r.{c.reason}"),
             content=await describe_object(session, c.object_type, c.object_id, lang))
    markup = kb([[btn(t(lang, "btn.ban"), f"adm:{c.id}:ban"),
                  btn(t(lang, "btn.delete"), f"adm:{c.id}:delete")],
                 [btn(t(lang, "btn.dismiss"), f"adm:{c.id}:dismiss")]])
    return text, markup


# ---------- команды админа ----------

@router.message(Command("admin"))
async def cmd_admin(message: Message, session: AsyncSession, lang: str, is_mod: bool) -> None:
    if not is_mod:
        return
    complaints = await open_complaints(session)
    if not complaints:
        return await message.answer(t(lang, "adm.no_complaints") + "\n\n" + t(lang, "adm.usage"))
    for c in complaints:
        text, markup = await complaint_message(session, c, lang)
        await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("adm:"))
async def admin_action(cb: CallbackQuery, session: AsyncSession, lang: str, is_mod: bool) -> None:
    if not is_mod:
        return await cb.answer()
    _, cid, action = cb.data.split(":")
    if action not in ("ban", "delete", "dismiss"):
        return await cb.answer()
    try:
        c = await resolve_complaint(session, int(cid), action)
    except ServiceError:
        return await cb.answer(t(lang, "bk.err.already"), show_alert=True)
    names = {"ban": "btn.ban", "delete": "btn.delete", "dismiss": "btn.dismiss"}
    await show(cb, t(lang, "adm.done", id=c.id, action=t(lang, names[action])))


@router.message(Command("ban", "unban"))
async def cmd_ban(message: Message, command: CommandObject, session: AsyncSession,
                  lang: str, is_admin: bool) -> None:
    if not is_admin:
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        return await message.answer(t(lang, "adm.usage"))
    banned = command.command == "ban"
    if not await set_ban(session, int(arg), banned):
        return await message.answer(t(lang, "adm.not_found"))
    await message.answer(t(lang, "adm.banned" if banned else "adm.unbanned", id=arg))


@router.message(Command("backup"))
async def cmd_backup(message: Message, bot: Bot, lang: str, is_admin: bool,
                     admin_ids: frozenset[int], db_path: Path | None) -> None:
    if not is_admin:
        return
    if db_path is None:
        return await message.answer(t(lang, "adm.backup_none"))
    await send_backup(bot, frozenset({message.from_user.id}), db_path, lang)


@router.message(Command("post"))
async def cmd_post(message: Message, bot: Bot, session: AsyncSession, lang: str, is_admin: bool,
                   road_channel: str | None, channel_lang: str) -> None:
    """Опубликовать сводку тракта в канал сейчас."""
    if not is_admin:
        return
    channel = await channel_id(session, road_channel)
    if not channel:
        return await message.answer(t(lang, "adm.post_none"))
    result = await post_summary(bot, channel, channel_lang, session)
    await message.answer(t(lang, f"adm.post_{result}"))


@router.message(Command("stats"))
async def cmd_stats(message: Message, session: AsyncSession, lang: str, is_admin: bool) -> None:
    if not is_admin:
        return
    await message.answer(t(lang, "adm.stats", **await stats(session, local_now())))
