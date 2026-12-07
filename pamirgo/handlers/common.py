from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import LANGUAGES, all_variants, t
from ..models import User
from ..places import CURRENCIES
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


async def send_menu(message: Message, lang: str) -> None:
    await message.answer(t(lang, "start.menu"), reply_markup=main_menu(lang))


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext, user: User, lang: str) -> None:
    await state.clear()
    if user.lang is None:
        await message.answer(t(lang, "lang.choose"), reply_markup=lang_kb())
        return
    await send_menu(message, lang)


@router.message(Command("lang"))
async def cmd_lang(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t(None, "lang.choose"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(cb: CallbackQuery, user: User) -> None:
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
    await send_menu(cb.message, code)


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
