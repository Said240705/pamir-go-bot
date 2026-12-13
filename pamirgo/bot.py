from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy.ext.asyncio import async_sessionmaker

from .handlers import all_routers
from .middlewares import DbUserMiddleware


def make_bot(token: str, **kwargs) -> Bot:
    return Bot(token, default=DefaultBotProperties(
        parse_mode=ParseMode.HTML, link_preview_is_disabled=True), **kwargs)


def make_dispatcher(sessionmaker: async_sessionmaker, admin_ids: frozenset[int],
                    db_path: Path | None = None, road_channel: str | None = None,
                    channel_lang: str = "ru", media_dir: Path | None = None) -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage(), admin_ids=admin_ids, db_path=db_path,
                    road_channel=road_channel, channel_lang=channel_lang, media_dir=media_dir,
                    sessionmaker=sessionmaker)
    mw = DbUserMiddleware(sessionmaker, admin_ids)
    dp.message.outer_middleware(mw)
    dp.callback_query.outer_middleware(mw)
    for router in all_routers():
        dp.include_router(router)
    return dp
