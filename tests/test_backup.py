import gzip
import sqlite3

from aiogram.methods import SendDocument

from pamirgo.backup import make_backup, send_backup, sqlite_path
from tests.test_flows import ADMIN, FakeSession
from pamirgo.bot import make_bot


def make_db(path):
    con = sqlite3.connect(path)
    con.execute("create table users(id integer primary key, name text)")
    con.execute("insert into users values (1, 'Саид')")
    con.commit()
    con.close()


def test_sqlite_path():
    assert str(sqlite_path("sqlite+aiosqlite:////opt/pamirgo/data/bot.db")) == "/opt/pamirgo/data/bot.db"
    assert sqlite_path("postgresql+asyncpg://u@h/db") is None
    assert sqlite_path("sqlite+aiosqlite:///:memory:") is None


def test_make_backup_is_restorable_and_rotates(tmp_path):
    db = tmp_path / "bot.db"
    make_db(db)
    for _ in range(9):
        packed = make_backup(db, keep=3)
    files = sorted((tmp_path / "backups").glob("*.db.gz"))
    assert len(files) <= 3 and packed in files
    restored = tmp_path / "restored.db"
    restored.write_bytes(gzip.decompress(packed.read_bytes()))
    con = sqlite3.connect(restored)
    assert con.execute("select name from users").fetchall() == [("Саид",)]
    con.close()


async def test_send_backup_to_admins(tmp_path):
    db = tmp_path / "bot.db"
    make_db(db)
    fake = FakeSession()
    bot = make_bot("1:TEST", session=fake)
    sent = await send_backup(bot, frozenset({ADMIN}), db)
    assert sent == 1
    doc = [c for c in fake.calls if isinstance(c, SendDocument)][0]
    assert doc.chat_id == ADMIN and "Резервная копия" in doc.caption
