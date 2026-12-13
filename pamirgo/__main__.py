import asyncio
import logging
import os
from pathlib import Path

from aiogram.exceptions import TelegramAPIError
from aiogram.types import MenuButtonCommands, MenuButtonWebApp, WebAppInfo
from aiohttp import web

from .backup import backup_loop, sqlite_path
from .channel import digest_loop, summary_loop
from .bot import make_bot, make_dispatcher
from .config import load_config
from .db import init_db, make_engine, make_sessionmaker
from .jobs import jobs_loop
from .links import set_app_url
from .webapp import make_webapp


def media_dir(db_path: Path | None) -> Path:
    """Фото объявлений — рядом с базой (служба может писать только в папку data)."""
    env = os.getenv("MEDIA_DIR", "").strip()
    if env:
        return Path(env)
    return db_path.parent / "media" if db_path else Path("data/media")


async def start_web_server(config, sessionmaker, bot, media: Path) -> web.AppRunner | None:
    """HTTP-сервер: Mini App (если задан WEBAPP_URL) и проверка здоровья для хостингов с PORT.

    На своём сервере слушаем только 127.0.0.1 — наружу с HTTPS выпускает Caddy.
    Хостинги вроде Render задают PORT и сами дают HTTPS — тогда слушаем 0.0.0.0.
    """
    paas_port = os.getenv("PORT")
    if not config.webapp_url and not paas_port:
        return None
    app = make_webapp(sessionmaker, bot, config.bot_token, admin_ids=config.admin_ids, media_dir=media)
    host, port = ("0.0.0.0", int(paas_port)) if paas_port else ("127.0.0.1", config.webapp_port)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    logging.info("Веб-сервер на %s:%s", host, port)
    return runner


async def setup_menu_button(bot, url: str | None) -> None:
    """Кнопка «Открыть» слева от поля ввода в чате с ботом."""
    if url:
        button = MenuButtonWebApp(text="Pamir Go", web_app=WebAppInfo(url=url))
    else:
        button = MenuButtonCommands()
    try:
        await bot.set_chat_menu_button(menu_button=button)
    except TelegramAPIError as e:  # например, Telegram не принял адрес — бот всё равно работает
        logging.warning("Не удалось поставить кнопку меню: %s", e)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
    engine = make_engine(config.database_url, config.db_connect_args)
    await init_db(engine)
    bot = make_bot(config.bot_token)
    set_app_url(config.webapp_url)
    db_path = sqlite_path(config.database_url)
    sessionmaker = make_sessionmaker(engine)
    media = media_dir(db_path)
    dp = make_dispatcher(sessionmaker, config.admin_ids, db_path, config.road_channel, config.channel_lang, media)
    web_runner = await start_web_server(config, sessionmaker, bot, media)
    tasks: list[asyncio.Task] = []
    try:
        me = await bot.get_me()
        logging.info("Бот @%s запущен", me.username)
        await bot.delete_webhook(drop_pending_updates=False)
        await setup_menu_button(bot, config.webapp_url)
        if db_path and config.admin_ids:
            tasks.append(asyncio.create_task(backup_loop(bot, config.admin_ids, db_path)))
        tasks.append(asyncio.create_task(jobs_loop(bot, sessionmaker, media)))
        # канал берётся из настроек (/channel в боте) или ROAD_CHANNEL; пока его нет — циклы молчат
        tasks.append(asyncio.create_task(
            summary_loop(bot, config.road_channel, config.channel_lang, sessionmaker)))
        tasks.append(asyncio.create_task(
            digest_loop(bot, config.road_channel, config.channel_lang, sessionmaker)))
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        for task in tasks:
            task.cancel()
        if web_runner:
            await web_runner.cleanup()
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
