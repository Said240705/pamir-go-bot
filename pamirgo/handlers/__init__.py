from aiogram import F, Router
from aiogram.types import Message

from ..i18n import t
from ..ui import main_menu
from . import account, admin, channel_admin, common, launch, moderation, my, parcels, reminders, road, search, trip_create


def fallback_router() -> Router:
    router = Router(name="fallback")

    @router.message(F.chat.type == "private")
    async def unknown(message: Message, lang: str) -> None:
        await message.answer(t(lang, "menu_hint"), reply_markup=main_menu(lang))

    return router


def all_routers() -> list[Router]:
    # common идёт первым: /start, /cancel и настройки работают в любом состоянии.
    return [
        common.router, admin.router, channel_admin.router, launch.router, trip_create.router, search.router, road.router,
        parcels.router, my.router, account.router, reminders.router, moderation.router, fallback_router(),
    ]
