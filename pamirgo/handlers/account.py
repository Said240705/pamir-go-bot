"""Подтверждение номера для приложения.

Приложение вызывает Telegram.WebApp.requestContact: Telegram присылает боту сообщение с контактом
самого пользователя. Такой номер подделать нельзя — считаем его подтверждённым.
(В приложении номер проверяется ещё и по подписи ответа; это — запасной путь для старых клиентов.)
"""

from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from ..i18n import t
from ..models import User
from ..services import verify_phone
from .trip_create import normalize_phone

router = Router(name="account")


@router.message(F.contact)
async def own_contact(message: Message, session: AsyncSession, user: User, lang: str) -> None:
    contact = message.contact
    if contact.user_id != message.from_user.id:
        return await message.answer(t(lang, "acc.phone_not_own"))
    phone = normalize_phone(contact.phone_number)
    if phone is None:
        return await message.answer(t(lang, "acc.phone_not_own"))
    await verify_phone(session, user, phone)
    await message.answer(t(lang, "acc.phone_ok"))
