"""Mini App: статические файлы + API на одном aiohttp-сервере.

Сервер слушает 127.0.0.1, наружу его выпускает Caddy с HTTPS (см. webapp.sh).
"""

from pathlib import Path

from aiogram import Bot
from aiohttp import web
from sqlalchemy.ext.asyncio import async_sessionmaker

from .api import BOT, SESSIONMAKER, TOKEN, auth_middleware, setup_routes
from .api_board import ADMINS, MEDIA, setup_board_routes
from .api_account import setup_account_routes
from .api_social import setup_social_routes

STATIC = Path(__file__).parent / "static"


@web.middleware
async def no_cache_html(request: web.Request, handler):
    """index.html не кешируем, чтобы обновления приходили сразу; js/css — версионируются в ссылке."""
    response = await handler(request)
    if request.path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-cache"
    elif request.path.startswith(("/static/", "/media/")):
        response.headers["Cache-Control"] = "public, max-age=604800"
    return response


async def index(_: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC / "index.html")


async def health(_: web.Request) -> web.Response:
    return web.Response(text="ok")


def make_webapp(sessionmaker: async_sessionmaker, bot: Bot, bot_token: str, *,
                admin_ids: frozenset[int] = frozenset(), media_dir: Path = Path("data/media")) -> web.Application:
    # 64 КБ хватает для JSON; фото объявлений читаются отдельно, со своим пределом (api_board.upload_photo)
    app = web.Application(middlewares=[no_cache_html, auth_middleware], client_max_size=64 * 1024)
    app[BOT], app[TOKEN], app[SESSIONMAKER] = bot, bot_token, sessionmaker
    app[ADMINS], app[MEDIA] = admin_ids, media_dir
    setup_routes(app)
    setup_account_routes(app)
    setup_social_routes(app)
    setup_board_routes(app)
    app.router.add_get("/", index)
    app.router.add_get("/healthz", health)
    app.router.add_static("/static/", STATIC)
    return app
