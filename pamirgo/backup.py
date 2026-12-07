"""Резервные копии базы SQLite: каждую ночь копия уходит админам в Telegram.

Последние KEEP копий также хранятся на сервере в data/backups/.
Для PostgreSQL копии делает сам хостинг БД — здесь ничего не происходит.
"""

import asyncio
import gzip
import logging
import shutil
import sqlite3
from datetime import timedelta
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import FSInputFile

from .i18n import t
from .timeutil import local_now

log = logging.getLogger(__name__)
KEEP = 7
BACKUP_HOUR = 3  # 03:00 по Душанбе


def sqlite_path(database_url: str) -> Path | None:
    if database_url.startswith("sqlite") and ":///" in database_url:
        path = database_url.split(":///", 1)[1]
        if path and path != ":memory:":
            return Path(path)
    return None


def make_backup(db_path: Path, keep: int = KEEP) -> Path:
    """Согласованная копия через sqlite backup API (безопасно при работающем боте), сжатая gzip."""
    folder = db_path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = local_now().strftime("%Y-%m-%d_%H%M%S")
    raw = folder / f"pamirgo_{stamp}.db"
    src = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    dst = sqlite3.connect(raw)
    try:
        src.backup(dst)
    finally:
        src.close()
        dst.close()
    packed = folder / f"{raw.name}.gz"
    with open(raw, "rb") as f_in, gzip.open(packed, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw.unlink()
    for old in sorted(folder.glob("pamirgo_*.db.gz"))[:-keep]:
        old.unlink()
    return packed


async def send_backup(bot: Bot, admin_ids: frozenset[int], db_path: Path, lang: str = "ru") -> int:
    packed = await asyncio.to_thread(make_backup, db_path)
    caption = t(lang, "adm.backup_caption", date=local_now().strftime("%d.%m.%Y %H:%M"),
                size=max(1, packed.stat().st_size // 1024))
    sent = 0
    for admin_id in admin_ids:
        try:
            await bot.send_document(admin_id, FSInputFile(packed), caption=caption)
            sent += 1
        except TelegramAPIError as e:
            log.warning("backup send failed admin=%s: %s", admin_id, e)
    return sent


def seconds_until(hour: int) -> float:
    now = local_now()
    target = now.replace(hour=hour, minute=0, second=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def backup_loop(bot: Bot, admin_ids: frozenset[int], db_path: Path) -> None:
    while True:
        await asyncio.sleep(seconds_until(BACKUP_HOUR))
        try:
            await send_backup(bot, admin_ids, db_path)
        except Exception:  # копия не должна ронять бота
            log.exception("nightly backup failed")
