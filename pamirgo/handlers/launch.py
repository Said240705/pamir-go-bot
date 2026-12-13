"""Режим запуска: пока работает только доска объявлений, бот — это кнопка приложения и уведомления.
Кнопки старого меню (поездки, посылки, тракт) отвечают, что раздел скоро появится.
Разделы включает админ командой /features — тогда всё работает как раньше."""

from aiogram import F, Router
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from ..board import features
from ..i18n import all_variants, t
from ..links import app_kb

router = Router(name="launch")
MENU_KEYS = ("btn.create_trip", "btn.find_trip", "btn.road", "btn.parcels", "btn.my")


async def launch_mode(session: AsyncSession) -> bool:
    return not (await features(session))["rides"]


async def send_launch(message: Message, lang: str, remove_keyboard: bool = False) -> None:
    markup = app_kb(t(lang, "btn.open_app"))
    if remove_keyboard:  # убрать старую клавиатуру меню
        await message.answer(t(lang, "launch.soon"), reply_markup=ReplyKeyboardRemove())
    await message.answer(t(lang, "launch.text"), reply_markup=markup or ReplyKeyboardRemove())


@router.message(F.text.in_(set().union(*(all_variants(k) for k in MENU_KEYS))))
async def old_menu(message: Message, session: AsyncSession, lang: str) -> None:
    if not await launch_mode(session):
        raise SkipHandler()
    await send_launch(message, lang, remove_keyboard=True)
