import asyncio
import logging
import os

from aiohttp import web

from .backup import backup_loop, sqlite_path
from .bot import make_bot, make_dispatcher
from .config import load_config
from .db import init_db, make_engine, make_sessionmaker


async def start_health_server() -> web.AppRunner | None:
    """Некоторые хостинги (Timeweb Apps, Render) ждут HTTP-порт. Отвечаем "ok"."""
    port = os.getenv("PORT")
    if not port:
        return None
    app = web.Application()
    app.router.add_get("/", lambda _: web.Response(text="ok"))
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", int(port)).start()
    logging.info("Health-check на порту %s", port)
    return runner


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_config()
    engine = make_engine(config.database_url, config.db_connect_args)
    await init_db(engine)
    bot = make_bot(config.bot_token)
    db_path = sqlite_path(config.database_url)
    dp = make_dispatcher(make_sessionmaker(engine), config.admin_ids, db_path)
    health = await start_health_server()
    backup_task = None
    try:
        me = await bot.get_me()
        logging.info("Бот @%s запущен", me.username)
        await bot.delete_webhook(drop_pending_updates=False)
        if db_path and config.admin_ids:
            backup_task = asyncio.create_task(backup_loop(bot, config.admin_ids, db_path))
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        if backup_task:
            backup_task.cancel()
        if health:
            await health.cleanup()
        await bot.session.close()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
