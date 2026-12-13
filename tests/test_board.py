"""Доска объявлений: правила подачи, поиск, фото без геометки, контакты только после регистрации."""

from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from pamirgo.board import (
    LIFETIME, MAX_PER_DAY, cleanup_media, close_listing, count_by_category, create_listing,
    due_expiry_notices, renew_listing, save_photo, search_listings, strip_jpeg_metadata,
)
from pamirgo.bot import make_bot
from pamirgo.models import Listing, Photo, User
from pamirgo.services import ServiceError, get_or_create_user, save_identity, set_ban, verify_phone
from pamirgo.timeutil import local_now
from pamirgo.webapp import make_webapp
from pamirgo.webapp.auth import sign_init_data
from tests.test_flows import FakeSession

TOKEN = "1:TEST"
SELLER, BUYER, GUEST, ADMIN = 300, 400, 500, 999


def seg(marker: int, payload: bytes) -> bytes:
    return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload


# Маленький «JPEG»: JFIF, EXIF с координатами, таблица, начало картинки и данные.
EXIF = seg(0xE1, b"Exif\x00\x00GPS 38.5N 68.7E")
JPEG = (b"\xff\xd8" + seg(0xE0, b"JFIF\x00\x01\x01") + EXIF + seg(0xFE, b"comment")
        + seg(0xDB, b"\x00" + bytes(64)) + seg(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"\x12\x34\xff\x00\x56"
        + b"\xff\xd9")


def test_strip_jpeg_metadata():
    clean = strip_jpeg_metadata(JPEG)
    assert clean.startswith(b"\xff\xd8") and clean.endswith(b"\xff\xd9")
    assert b"Exif" not in clean and b"GPS" not in clean and b"comment" not in clean
    assert b"JFIF" in clean and b"\x12\x34\xff\x00\x56" in clean
    for bad in (b"", b"GIF89a....", b"\x89PNG\r\n\x1a\n", JPEG[:30], b"\xff\xd8\xff\xe0\x00"):
        with pytest.raises(ServiceError):
            strip_jpeg_metadata(bad)


async def person(s, uid, first="Саид", last="Мамадбеков", username=None):
    u = await get_or_create_user(s, uid, f"U{uid}", username)
    await verify_phone(s, u, f"+99290000{uid:04d}")
    await save_identity(s, uid, first, last)
    return u


def ad(**kw):
    return {"category": "rent", "place": "dushanbe", "title": "Сдаю Комнату студенту",
            "text": "Сино, рядом с университетом.\nТолько девушкам.", "price": "1200", **kw}


async def test_create_rules_and_limits(session):
    now = local_now()
    guest = await get_or_create_user(session, GUEST, "Гость", "guest")
    with pytest.raises(ServiceError) as e:
        await create_listing(session, guest, ad(), now)
    assert e.value.code == "register_required"

    seller = await person(session, SELLER)
    for data, code in [(ad(category="cars"), "bad_category"), (ad(place="paris"), "bad_place"),
                       (ad(title="  а "), "bad_title"), (ad(text="я" * 1001), "bad_text"),
                       (ad(price="дёшево"), "bad_price"), (ad(price=-5), "bad_price"),
                       (ad(show_phone=False), "no_contact"),   # без @username и без номера — не связаться
                       (ad(photos=["nope.jpg"]), "bad_photo")]:
        with pytest.raises(ServiceError) as e:
            await create_listing(session, seller, data, now)
        assert e.value.code == code, data

    x = await create_listing(session, seller, ad(title="  Сдаю   Комнату  ", price=""), now)
    assert x.title == "Сдаю Комнату" and x.price is None and x.currency == "TJS"
    assert x.text.startswith("Сино") and "\n" in x.text and x.expires_at == now + LIFETIME
    for _ in range(MAX_PER_DAY - 1):
        await create_listing(session, seller, ad(), now)
    with pytest.raises(ServiceError) as e:
        await create_listing(session, seller, ad(), now)
    assert e.value.code == "daily_limit"
    # назавтра можно снова; удаление не обнуляет лимит, но и не мешает
    assert await create_listing(session, seller, ad(), now + timedelta(days=1, minutes=1))


async def test_search_counts_and_visibility(session):
    now = local_now()
    seller = await person(session, SELLER)
    buyer = await person(session, BUYER, "Мадина", "Шоева")
    a = await create_listing(session, seller, ad(), now - timedelta(hours=2))
    b = await create_listing(session, seller, ad(category="sell", place="khorog", title="Продаю Prado 2008",
                                                 text="Обмен не интересует"), now - timedelta(hours=1))
    c = await create_listing(session, buyer, ad(category="job", title="Нужен повар в кафе", text=""), now)

    assert [x.id for x in await search_listings(session, now)] == [c.id, b.id, a.id]   # свежие сверху
    assert [x.id for x in await search_listings(session, now, query="КОМНАТУ")] == [a.id]  # кириллица без регистра
    assert [x.id for x in await search_listings(session, now, query="prado обмен")] == [b.id]
    assert await search_listings(session, now, query="100%") == []
    assert [x.id for x in await search_listings(session, now, category="sell")] == [b.id]
    assert [x.id for x in await search_listings(session, now, place="dushanbe")] == [c.id, a.id]
    counts = await count_by_category(session, now)
    assert counts["rent"] == 1 and counts["sell"] == 1 and counts["job"] == 1 and counts["buy"] == 0

    await close_listing(session, b.id, seller.id)
    with pytest.raises(ServiceError):
        await close_listing(session, c.id, seller.id)          # чужое
    await set_ban(session, BUYER, True)
    assert [x.id for x in await search_listings(session, now)] == [a.id]
    assert await search_listings(session, now + LIFETIME) == []   # срок истёк


async def test_renew_and_expiry_notice(session):
    now = local_now()
    seller = await person(session, SELLER)
    x = await create_listing(session, seller, ad(), now)
    with pytest.raises(ServiceError) as e:
        await renew_listing(session, x.id, seller.id, now)
    assert e.value.code == "too_early_renew"
    later = now + LIFETIME - timedelta(days=1)
    assert [y.id for y in await due_expiry_notices(session, later)] == [x.id]
    assert await due_expiry_notices(session, now) == []
    await renew_listing(session, x.id, seller.id, later)
    assert x.expires_at == later + LIFETIME
    # истёкшее тоже можно продлить
    await renew_listing(session, x.id, seller.id, later + LIFETIME + timedelta(days=5))


async def test_photos_attach_and_cleanup(session, tmp_path):
    now = local_now()
    seller = await person(session, SELLER)
    other = await person(session, BUYER, "Мадина", "Шоева")
    p1 = await save_photo(session, SELLER, JPEG, tmp_path, now)
    p2 = await save_photo(session, SELLER, JPEG, tmp_path, now)
    foreign = await save_photo(session, BUYER, JPEG, tmp_path, now)
    stray = await save_photo(session, SELLER, JPEG, tmp_path, now - timedelta(days=2))
    assert b"GPS" not in (tmp_path / p1.name).read_bytes()
    with pytest.raises(ServiceError):
        await save_photo(session, SELLER, b"not a jpeg", tmp_path, now)

    for names in ([foreign.name], [p1.name, p1.name]):
        with pytest.raises(ServiceError) as e:
            await create_listing(session, seller, ad(photos=names), now)
        assert e.value.code == "bad_photo"
    x = await create_listing(session, seller, ad(photos=[p2.name, p1.name]), now)
    assert (p2.listing_id, p2.position, p1.position) == (x.id, 0, 1)
    with pytest.raises(ServiceError):   # фото уже в другом объявлении
        await create_listing(session, other, ad(photos=[p1.name]), now)

    # брошенное при подаче фото старше суток удаляется, свежее и прикреплённые — нет
    assert await cleanup_media(session, tmp_path, now) == 1
    assert not (tmp_path / stray.name).exists() and (tmp_path / foreign.name).exists()
    x.status = "deleted"
    assert await cleanup_media(session, tmp_path, now) == 2
    assert not (tmp_path / p1.name).exists() and await session.get(Photo, p1.name) is None


# ---------- API ----------

def h(uid, username=None):
    user = {"id": uid, "first_name": f"U{uid}", **({"username": username} if username else {})}
    return {"X-Init-Data": sign_init_data(user, TOKEN)}


@pytest.fixture
async def app(sessionmaker, tmp_path):
    fake = FakeSession()
    async with sessionmaker() as s, s.begin():
        await person(s, SELLER, "Давлат", "Шарипов", username="davlat")
        await person(s, BUYER, "Мадина", "Шоева")
        await get_or_create_user(s, ADMIN, "Admin", None)
    client = TestClient(TestServer(make_webapp(sessionmaker, make_bot(TOKEN, session=fake), TOKEN,
                                               admin_ids=frozenset({ADMIN}), media_dir=tmp_path)))
    await client.start_server()
    client.fake, client.sessionmaker, client.media = fake, sessionmaker, tmp_path
    yield client
    await client.close()


async def test_api_flow(app):
    r = await app.post("/api/photos", data=JPEG, headers={**h(SELLER), "Content-Type": "image/jpeg"})
    assert r.status == 200
    photo = await r.json()
    assert (await app.post("/api/photos", data=b"x" * 2_000_000, headers=h(SELLER))).status == 400
    assert (await app.post("/api/photos", data=b"GIF89a", headers=h(SELLER))).status == 400

    r = await app.post("/api/board", json=ad(photos=[photo["name"]]), headers=h(GUEST))
    assert r.status == 403 and (await r.json())["error"] == "register_required"
    r = await app.post("/api/board", json=ad(photos=[photo["name"]], price=1500), headers=h(SELLER))
    assert r.status == 200
    lid = (await r.json())["listing"]["id"]
    r = await app.post("/api/board", json=ad(category="sell", title="Продам телефон", price=None,
                                             show_phone=False), headers=h(SELLER, "davlat"))
    assert r.status == 200
    lid2 = (await r.json())["listing"]["id"]

    items = (await (await app.get("/api/board?cat=rent", headers=h(GUEST))).json())["items"]
    assert len(items) == 1 and items[0]["price_text"] == "1500 смн/мес" and items[0]["photo"] == photo["url"]
    assert (await app.get(photo["url"])).status == 200          # фото открываются без подписи (имя случайное)
    assert (await app.get("/media/../bot.db")).status == 404
    found = (await (await app.get("/api/board?q=телефон", headers=h(GUEST))).json())["items"]
    assert [x["id"] for x in found] == [lid2] and found[0]["price_text"] == "Цена договорная"

    boot = await (await app.get("/api/bootstrap", headers=h(GUEST))).json()
    assert boot["board"]["counts"]["rent"] == 1 and len(boot["board"]["latest"]) == 2
    assert boot["strings"]["app.cat.rent"] == "Сдаю жильё" and boot["strings"]["cm.r.spam"] == "Спам"

    # контакты: гостю без регистрации — нет, зарегистрированному — да
    d = await (await app.get(f"/api/board/{lid}", headers=h(GUEST))).json()
    assert d["contact"] is None and d["author"]["name"] == "Давлат Ш." and not d["own"]
    assert d["photos"] == [photo["url"]] and "Сино" in d["text"]
    d = await (await app.get(f"/api/board/{lid}", headers=h(BUYER))).json()
    assert d["contact"] == {"phone": f"+99290000{SELLER:04d}", "username": "davlat"}
    d = await (await app.get(f"/api/board/{lid2}", headers=h(BUYER))).json()
    assert d["contact"] == {"phone": None, "username": "davlat"}      # номер скрыт автором
    d = await (await app.get(f"/api/board/{lid}", headers=h(SELLER))).json()
    assert d["own"] and d["status"] == "active" and not d["can_renew"]

    # жалоба уходит админу, повторная — нет
    r = await app.post(f"/api/board/{lid}/complain", json={"reason": "spam"}, headers=h(BUYER))
    assert r.status == 200
    to_admin = [c for c in app.fake.calls if getattr(c, "chat_id", None) == ADMIN]
    assert to_admin and "Сдаю Комнату студенту" in to_admin[0].text
    assert (await app.post(f"/api/board/{lid}/complain", json={"reason": "spam"}, headers=h(BUYER))).status == 409
    assert (await app.post(f"/api/board/{lid}/complain", json={"reason": "spam"}, headers=h(SELLER))).status == 409

    # свои объявления: снять, удалить; чужие — нельзя
    assert (await app.post(f"/api/board/{lid}/close", headers=h(BUYER))).status == 404
    assert (await app.post(f"/api/board/{lid}/renew", headers=h(SELLER))).status == 400
    assert (await app.post(f"/api/board/{lid}/close", headers=h(SELLER))).status == 200
    assert (await app.get(f"/api/board/{lid}", headers=h(BUYER))).status == 404
    mine = (await (await app.get("/api/my/listings", headers=h(SELLER))).json())["items"]
    assert {x["id"]: x["status"] for x in mine} == {lid: "closed", lid2: "active"}
    assert (await app.delete(f"/api/board/{lid}", headers=h(SELLER))).status == 200
    mine = (await (await app.get("/api/my/listings", headers=h(SELLER))).json())["items"]
    assert [x["id"] for x in mine] == [lid2]
    async with app.sessionmaker() as s, s.begin():
        assert await cleanup_media(s, app.media, local_now()) == 1
    assert (await app.get(photo["url"])).status == 404


async def test_banned_author_hidden(app):
    r = await app.post("/api/board", json=ad(), headers=h(SELLER))
    lid = (await r.json())["listing"]["id"]
    async with app.sessionmaker() as s, s.begin():
        await set_ban(s, SELLER, True)
        assert (await s.get(User, SELLER)).is_banned
    assert (await app.get(f"/api/board/{lid}", headers=h(BUYER))).status == 404
    assert (await (await app.get("/api/board", headers=h(BUYER))).json())["items"] == []
    async with app.sessionmaker() as s:
        assert (await s.get(Listing, lid)).status == "active"
