"""Модераторы доски в боте: назначение (/mod), разделы приложения (/features), премодерация (/premod),
проверка новых объявлений и черновик из поста, пересланного из Telegram-группы."""

import asyncio
import logging
from html import escape
from pathlib import Path

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, MessageOriginHiddenUser, MessageOriginUser
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..board import (
    FEATURES, MOD_REASONS, PHOTO_MAX_BYTES, create_draft, features, find_phone, find_price, moderate, moderator_ids,
    premoderation, save_photo, set_feature, set_moderator, set_setting,
)
from ..board_events import listing_moderated, mod_rows, note_text
from ..i18n import t
from ..links import app_kb
from ..models import Listing, User
from ..services import ServiceError
from ..timeutil import local_now
from ..ui import btn, kb, user_link
from .common import show

log = logging.getLogger(__name__)
router = Router(name="moderation")
ALBUM_WAIT = 3.0  # сек: фото альбома приходят отдельными сообщениями — собираем их в один черновик
_albums: dict[tuple[int, str], dict] = {}
_tasks: set[asyncio.Task] = set()


# ---------- модераторы ----------

@router.message(Command("mod", "unmod"))
async def cmd_mod(message: Message, command: CommandObject, session: AsyncSession, lang: str,
                  is_admin: bool) -> None:
    if not is_admin:
        return
    arg = (command.args or "").strip()
    if not arg.isdigit():
        return await message.answer(t(lang, "mod.usage"))
    target = await session.get(User, int(arg))
    if target is None:
        return await message.answer(t(lang, "mod.unknown"))
    on = command.command == "mod"
    await set_moderator(session, target.id, on)
    await message.answer(t(lang, "mod.added" if on else "mod.removed", who=user_link(target)))


@router.message(Command("mods"))
async def cmd_mods(message: Message, session: AsyncSession, lang: str, is_admin: bool,
                   admin_ids: frozenset[int]) -> None:
    if not is_admin:
        return
    lines = []
    for uid in sorted(set(admin_ids) | await moderator_ids(session)):
        u = await session.get(User, uid)
        role = t(lang, "mod.role_admin") if uid in admin_ids else t(lang, "mod.role_mod")
        lines.append(f"• {user_link(u) if u else uid} [{uid}] — {role}")
    await message.answer(t(lang, "mod.list") + "\n" + "\n".join(lines) + "\n\n" + t(lang, "mod.usage"))


# ---------- разделы приложения и премодерация ----------

async def features_view(session: AsyncSession, lang: str):
    state = await features(session)
    word = {True: t(lang, "ft.on"), False: t(lang, "ft.off")}
    text = t(lang, "ft.text", **{k: word[v] for k, v in state.items()})
    rows = [[btn(t(lang, f"ft.btn.{k}", state=word[state[k]]), f"ft:{k}")] for k in FEATURES]
    return text, kb(rows)


@router.message(Command("features"))
async def cmd_features(message: Message, session: AsyncSession, lang: str, is_admin: bool) -> None:
    if not is_admin:
        return
    text, markup = await features_view(session, lang)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("ft:"))
async def cb_feature(cb: CallbackQuery, session: AsyncSession, lang: str, is_admin: bool) -> None:
    name = cb.data.split(":", 1)[1]
    if not is_admin or name not in FEATURES:
        return await cb.answer()
    await set_feature(session, name, not (await features(session))[name])
    text, markup = await features_view(session, lang)
    await show(cb, text, markup)


@router.message(Command("premod"))
async def cmd_premod(message: Message, command: CommandObject, session: AsyncSession, lang: str,
                     is_admin: bool) -> None:
    if not is_admin:
        return
    arg = (command.args or "").strip().lower()
    if arg in ("on", "off"):
        await set_setting(session, "premod", arg)
    await message.answer(t(lang, "pm.on" if await premoderation(session) else "pm.off"))


# ---------- проверка объявлений ----------

class ModNote(StatesGroup):
    text = State()


def reasons_kb(lang: str, action: str, lid: int):
    """Причины для «На доработку» (f) и «Отклонить» (r): готовые и «своими словами»."""
    rows = [[btn(t(lang, f"mr.{code}"), f"mdr:{action}:{lid}:{code}")] for code in MOD_REASONS]
    rows.append([btn(t(lang, "btn.own_reason"), f"mdr:{action}:{lid}:own")])
    rows.append([btn(t(lang, "btn.back"), f"mdr:menu:{lid}")])
    return kb(rows)


async def apply_moderation(bot: Bot, session: AsyncSession, lang: str, lid: int, action: str,
                           reasons=None, text: str | None = None):
    x = await moderate(session, lid, action, local_now(), reasons=reasons, text=text)
    await listing_moderated(bot, session, x, action)
    done = t(lang, "mdr.done_" + action, title=escape(x.title))
    reason = note_text(lang, x)
    return done + ("\n" + reason if reason else "")


@router.callback_query(F.data.startswith("mdr:"))
async def cb_moderate(cb: CallbackQuery, bot: Bot, session: AsyncSession, lang: str, is_mod: bool,
                      state: FSMContext) -> None:
    parts = cb.data.split(":")
    if not is_mod or len(parts) < 3 or not parts[2].isdigit():
        return await cb.answer()
    action, lid = parts[1], int(parts[2])
    x = await session.get(Listing, lid)
    if x is None:
        return await cb.answer(t(lang, "mdr.already"), show_alert=True)
    if action in ("fix", "reject") and len(parts) == 3:   # выбрать причину
        await cb.answer()
        if x.status not in ("pending", "fix", "active"):
            return await cb.answer(t(lang, "mdr.already"), show_alert=True)
        await cb.message.edit_reply_markup(reply_markup=reasons_kb(lang, action[0], lid))
        return
    if action == "menu":
        await cb.answer()
        await cb.message.edit_reply_markup(reply_markup=kb(mod_rows(lang, lid)))
        return
    if action in ("f", "r") and len(parts) == 4:
        full = "fix" if action == "f" else "reject"
        if parts[3] == "own":
            await state.set_state(ModNote.text)
            await state.update_data(action=full, lid=lid)
            await cb.answer()
            return await bot.send_message(cb.from_user.id, t(lang, "mdr.write_reason", title=escape(x.title)))
        if parts[3] not in MOD_REASONS:
            return await cb.answer()
        action, reasons = full, [parts[3]]
    elif action == "approve":
        reasons = None
    else:
        return await cb.answer()
    try:
        text = await apply_moderation(bot, session, lang, lid, action, reasons)
    except ServiceError:
        return await cb.answer(t(lang, "mdr.already"), show_alert=True)
    await show(cb, text)


@router.message(ModNote.text, F.text)
async def mod_reason_text(message: Message, bot: Bot, session: AsyncSession, lang: str, is_mod: bool,
                          state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    if not is_mod:
        return
    try:
        text = await apply_moderation(bot, session, lang, data["lid"], data["action"], text=message.text)
    except ServiceError:
        return await message.answer(t(lang, "mdr.already"))
    await message.answer(text)


# ---------- черновик из пересланного поста ----------

async def photo_bytes(bot: Bot, message: Message) -> bytes | None:
    if not message.photo:
        return None
    size = message.photo[-1]  # самое большое из готовых Telegram-размеров (до 1280 px)
    if size.file_size and size.file_size > PHOTO_MAX_BYTES:
        return None
    data = await bot.download(size.file_id)
    return data.read() if data else None


def origin_name(message: Message) -> str | None:
    origin = message.forward_origin
    if isinstance(origin, MessageOriginUser):
        return origin.sender_user.full_name
    if isinstance(origin, MessageOriginHiddenUser):
        return origin.sender_user_name
    return None


async def make_draft(bot: Bot, session: AsyncSession, message: Message, lang: str, text: str,
                     photos: list[str]) -> None:
    phone = find_phone(text)
    x = await create_draft(session, message.from_user.id, text, photos, local_now(),
                           phone=phone, price=find_price(text))
    if phone:
        x.contact_name = (origin_name(message) or "")[:64] or None
    lines = [t(lang, "draft.ready", title=x.title or "—", n=len(photos))]
    lines.append(t(lang, "draft.phone", phone=phone) if phone else t(lang, "draft.no_phone"))
    markup = app_kb(t(lang, "btn.open_draft"), edit=x.id)
    if markup is None:
        lines.append(t(lang, "draft.no_app"))
    await bot.send_message(message.chat.id, "\n".join(lines), reply_markup=markup)


async def _finish_album(bot: Bot, sessionmaker: async_sessionmaker, media_dir: Path, message: Message,
                        lang: str, key: tuple[int, str]) -> None:
    """Через ALBUM_WAIT, когда все фото альбома пришли, — один черновик. Пишем в базу только здесь,
    иначе параллельные обработчики сообщений альбома мешали бы друг другу (SQLite)."""
    await asyncio.sleep(ALBUM_WAIT)
    album = _albums.pop(key, {"blobs": [], "text": ""})
    blobs, text = album["blobs"], album["text"]
    try:
        async with sessionmaker() as session, session.begin():
            names = []
            for data in blobs:
                try:
                    names.append((await save_photo(session, key[0], data, media_dir, local_now(), mod=True)).name)
                except ServiceError:
                    pass
            await make_draft(bot, session, message, lang, text, names)
    except Exception:  # noqa: BLE001 — фоновая задача: ошибку пишем в лог
        log.exception("album draft failed")


async def _save_one(session: AsyncSession, uid: int, data: bytes | None, media_dir: Path | None) -> list[str]:
    if not data or media_dir is None:
        return []
    try:
        return [(await save_photo(session, uid, data, media_dir, local_now(), mod=True)).name]
    except ServiceError:
        return []


@router.message(StateFilter(None), F.chat.type == "private", F.forward_origin | F.photo)
async def mod_forward(message: Message, bot: Bot, session: AsyncSession, lang: str, is_mod: bool,
                      media_dir: Path | None, sessionmaker: async_sessionmaker | None) -> None:
    if not is_mod:
        return await message.answer(t(lang, "menu_hint"))
    text = message.caption or message.text or ""
    if message.media_group_id and sessionmaker is not None and media_dir is not None:
        # альбом регистрируем до скачивания: иначе медленная загрузка первого фото разбила бы его на два черновика
        key = (message.from_user.id, message.media_group_id)
        album = _albums.get(key)
        if album is None:
            album = _albums[key] = {"blobs": [], "text": ""}
            _tasks.add(task := asyncio.create_task(_finish_album(bot, sessionmaker, media_dir, message, lang, key)))
            task.add_done_callback(_tasks.discard)
        if text.strip() and not album["text"]:
            album["text"] = text  # подпись бывает у любого фото альбома
        data = await photo_bytes(bot, message)
        if data:
            album["blobs"].append(data)
        return
    data = await photo_bytes(bot, message)
    names = await _save_one(session, message.from_user.id, data, media_dir)
    if not text.strip() and not names:
        return await message.answer(t(lang, "draft.empty"))
    await make_draft(bot, session, message, lang, text, names)
