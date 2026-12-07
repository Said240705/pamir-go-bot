import os
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    database_url: str
    db_connect_args: dict


def normalize_db_url(url: str) -> tuple[str, dict]:
    """Приводит DATABASE_URL хостинга к формату SQLAlchemy async.

    postgres://... и postgresql://... -> postgresql+asyncpg://...
    asyncpg не понимает ?sslmode=..., поэтому переводим его в connect_args.
    """
    connect_args: dict = {}
    if url.startswith("postgres://"):
        url = "postgresql+asyncpg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://"):
        url = "postgresql+asyncpg://" + url[len("postgresql://"):]
    if url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(url)
        query = dict(parse_qsl(parts.query))
        sslmode = query.pop("sslmode", None)
        if sslmode and sslmode != "disable":
            connect_args["ssl"] = "require"
        url = urlunsplit(parts._replace(query=urlencode(query)))
    return url, connect_args


def load_config() -> Config:
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN не задан в переменных окружения")
    raw_admins = os.getenv("ADMIN_IDS", "").replace(" ", "")
    admins = frozenset(int(x) for x in raw_admins.split(",") if x)
    url, connect_args = normalize_db_url(
        os.getenv("DATABASE_URL", "").strip() or "sqlite+aiosqlite:///data/bot.db"
    )
    return Config(token, admins, url, connect_args)
