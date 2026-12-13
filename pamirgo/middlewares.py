from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject
from sqlalchemy.ext.asyncio import async_sessionmaker

from .i18n import DEFAULT_LANG, t
from .board import moderator_ids
from .services import get_or_create_user


class DbUserMiddleware(BaseMiddleware):
    """Открывает транзакцию, загружает пользователя, блокирует забаненных."""

    def __init__(self, sessionmaker: async_sessionmaker, admin_ids: frozenset[int]):
        self.sessionmaker = sessionmaker
        self.admin_ids = admin_ids

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None or tg_user.is_bot:
            return None
        async with self.sessionmaker() as session:
            async with session.begin():
                user = await get_or_create_user(
                    session, tg_user.id, tg_user.full_name, tg_user.username
                )
                is_admin = tg_user.id in self.admin_ids
                lang = user.lang or DEFAULT_LANG
                if user.is_banned and not is_admin:
                    if isinstance(event, Message):
                        await event.answer(t(lang, "banned"))
                    elif isinstance(event, CallbackQuery):
                        await event.answer(t(lang, "banned"), show_alert=True)
                    return None
                is_mod = is_admin or tg_user.id in await moderator_ids(session)
                data.update(session=session, user=user, lang=lang, is_admin=is_admin, is_mod=is_mod)
                return await handler(event, data)
