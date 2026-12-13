import random
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import LANGUAGES, all_variants, t
from ..links import app_kb
from ..models import User
from ..places import CURRENCIES, ROAD_EMOJI, ROAD_STATUSES
from ..services import count_open_parcels, count_upcoming_trips, is_stale, latest_reports
from ..timeutil import local_now
from ..ui import btn, kb, main_menu

router = Router(name="common")


async def show(event: Message | CallbackQuery, text: str,
               markup: InlineKeyboardMarkup | None = None) -> None:
    """В ответ на кнопку — редактируем сообщение (меньше мусора в чате)."""
    if isinstance(event, CallbackQuery):
        await event.answer()
        msg = event.message
        if isinstance(msg, Message) and msg.text is not None:
            try:
                await msg.edit_text(text, reply_markup=markup)
                return
            except TelegramBadRequest as e:
                if "not modified" in str(e):
                    return
        await event.bot.send_message(event.from_user.id, text, reply_markup=markup)
    else:
        await event.answer(text, reply_markup=markup)


def lang_kb() -> InlineKeyboardMarkup:
    flags = {"ru": "🇷🇺", "tg": "🇹🇯"}
    return kb([[btn(f"{flags.get(code, '🌐')} {texts['lang.name']}", f"lang:{code}")
                for code, texts in LANGUAGES.items()]])


def greeting_key(hour: int) -> str:
    if 5 <= hour < 11:
        return "greet.morning"
    if 11 <= hour < 17:
        return "greet.day"
    if 17 <= hour < 23:
        return "greet.evening"
    return "greet.night"


async def home_text(session: AsyncSession, user: User, lang: str) -> str:
    now = local_now()
    latest = await latest_reports(session)
    fresh = [r for r in latest.values() if not is_stale(r, now)]
    if fresh:
        counts = {s: sum(r.status == s for r in fresh) for s in ROAD_STATUSES}
        road = " · ".join(f"{ROAD_EMOJI[s]} {counts[s]}" for s in ROAD_STATUSES if counts[s])
    else:
        road = t(lang, "home.road_none")
    closed = [t(lang, f"seg.{r.segment}") for r in fresh if r.status == "closed"]
    return t(
        lang, "home",
        greeting=t(lang, greeting_key(now.hour)),
        name=escape((user.name or "").split(" ")[0] or "👋"),
        trips=await count_upcoming_trips(session, now),
        parcels=await count_open_parcels(session, now.date()),
        road=road,
        closed=t(lang, "home.closed", segs=", ".join(closed)) if closed else "",
        tip=t(lang, f"tip.{random.randint(1, 3)}"),
    )


async def send_menu(message: Message, session: AsyncSession, user: User, lang: str) -> None:
    from .launch import launch_mode, send_launch
    if await launch_mode(session):
        return await send_launch(message, lang)
    await message.answer(await home_text(session, user, lang), reply_markup=main_menu(lang))


async def _open_road(message: Message, state: FSMContext, session: AsyncSession, lang: str) -> None:
    from .road import overview  # road импортирует common, поэтому импорт здесь
    text, markup = await overview(session, lang)
    await message.answer(text, reply_markup=markup)


async def _new_trip(message: Message, state: FSMContext, session: AsyncSession, lang: str) -> None:
    from .trip_create import start_trip
    await start_trip(message, state, lang)


async def _parcels(message: Message, state: FSMContext, session: AsyncSession, lang: str) -> None:
    from .parcels import parcels_menu
    await parcels_menu(message, state, lang)


async def _my(message: Message, state: FSMContext, session: AsyncSession, lang: str) -> None:
    from .my import my_menu
    await my_menu(message, state, lang)


async def _launch(session: AsyncSession) -> bool:
    from .launch import launch_mode
    return await launch_mode(session)


DEEP_LINKS = {"road": _open_road, "report": _open_road, "new_trip": _new_trip,
              "parcels": _parcels, "my": _my}


async def open_app(message: Message, lang: str, args: str) -> bool:
    """Ссылки из канала: там кнопки приложения не работают, поэтому бот присылает свою."""
    if args == "app":
        markup = app_kb(t(lang, "btn.open_app"))
    elif args == "board":
        markup = app_kb(t(lang, "btn.open_board"), screen="board")
    elif args.startswith("l_") and args[2:].isdigit():
        markup = app_kb(t(lang, "btn.open_listing"), listing=args[2:])
    else:
        return False
    if markup is None:  # приложение не настроено
        return False
    await message.answer(t(lang, "start.open_app"), reply_markup=markup)
    return True


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext,
                    session: AsyncSession, user: User, lang: str) -> None:
    await state.clear()
    if user.lang is None:
        await message.answer(t(lang, "lang.choose"), reply_markup=lang_kb())
        return
    if command.args in DEEP_LINKS and await _launch(session):  # раздел ещё «скоро»
        return await send_menu(message, session, user, lang)
    if command.args in DEEP_LINKS:  # ссылки из канала и из Mini App
        await DEEP_LINKS[command.args](message, state, session, lang)
        return
    if command.args and await open_app(message, lang, command.args):
        return
    await send_menu(message, session, user, lang)


@router.message(Command("lang"))
async def cmd_lang(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t(None, "lang.choose"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(cb: CallbackQuery, session: AsyncSession, user: User) -> None:
    code = cb.data.split(":", 1)[1]
    if code not in LANGUAGES:
        await cb.answer()
        return
    user.lang = code
    await cb.answer(t(code, "st.saved"))
    try:
        await cb.message.delete()
    except TelegramBadRequest:
        pass
    await send_menu(cb.message, session, user, code)


@router.message(Command("help"))
async def cmd_help(message: Message, lang: str) -> None:
    await message.answer(t(lang, "help"), reply_markup=main_menu(lang))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext, lang: str) -> None:
    await state.clear()
    await message.answer(t(lang, "cancelled"), reply_markup=main_menu(lang))


@router.callback_query(F.data == "x")
async def cb_cancel(cb: CallbackQuery, state: FSMContext, lang: str) -> None:
    await state.clear()
    await show(cb, t(lang, "cancelled"))


# ---------- настройки ----------

def settings_text(user: User, lang: str) -> str:
    return t(lang, "st.menu", lang=t(lang, "lang.name"), cur=t(lang, f"cur.name.{user.currency}"))


def settings_kb(lang: str) -> InlineKeyboardMarkup:
    return kb([[btn(t(lang, "btn.lang"), "st:lang"), btn(t(lang, "btn.currency"), "st:cur")]])


@router.message(F.text.in_(all_variants("btn.settings")))
async def settings(message: Message, state: FSMContext, user: User, lang: str) -> None:
    await state.clear()
    await message.answer(settings_text(user, lang), reply_markup=settings_kb(lang))


@router.callback_query(F.data == "st:lang")
async def cb_settings_lang(cb: CallbackQuery) -> None:
    await show(cb, t(None, "lang.choose"), lang_kb())


@router.callback_query(F.data == "st:cur")
async def cb_settings_cur(cb: CallbackQuery, lang: str) -> None:
    await show(cb, t(lang, "st.cur_choose"),
               kb([[btn(t(lang, f"cur.name.{c}"), f"cur:{c}") for c in CURRENCIES]]))


@router.callback_query(F.data.startswith("cur:"))
async def cb_currency(cb: CallbackQuery, user: User, lang: str) -> None:
    code = cb.data.split(":", 1)[1]
    if code in CURRENCIES:
        user.currency = code
    await show(cb, t(lang, "st.saved") + "\n\n" + settings_text(user, lang), settings_kb(lang))
