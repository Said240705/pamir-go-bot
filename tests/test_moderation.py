"""Этап «как на Авито» и модераторы: фильтры, избранное, «Поднять», правка, премодерация,
черновик из пересланного поста, режим запуска и панель модератора в приложении."""

import asyncio
from datetime import datetime, timedelta

import pytest
import pytest_asyncio
from aiogram.types import MessageOriginUser, PhotoSize, User as TgUser
from sqlalchemy import text

from pamirgo.board import (
    bump_listing, clean_attrs, create_listing, favorite_listings, find_phone, find_price, is_moderator,
    moderate, record_view, search_listings, set_favorite, set_moderator, set_setting,
    similar_listings, update_listing,
)
from pamirgo.db import init_db, make_engine, make_sessionmaker
from pamirgo.handlers import moderation
from pamirgo.links import set_app_url
from pamirgo.models import Listing, Photo, User
from pamirgo.services import ServiceError
from pamirgo.timeutil import local_now
from tests.test_board import ADMIN, BUYER, GUEST, JPEG, SELLER, ad, h, person
from tests.test_board import app  # noqa: F401 — фикстура приложения
from tests.test_flows import Harness

MOD = 777


def test_find_phone_and_price():
    assert find_phone("Сдаю, тел 93 123 45 67") == "+992931234567"
    assert find_phone("+992 (90) 111-22-33 звоните") == "+992901112233"
    assert find_phone("WhatsApp +7 916 123 45 67") == "+79161234567"
    assert find_phone("8 916 123 45 67") == "+79161234567"
    assert find_phone("2-комн., 3 этаж, 1200 сомони") is None
    assert find_price("Цена 1 200 сомони в месяц") == 1200
    assert find_price("2500смн") == 2500 and find_price("500 tjs") == 500
    assert find_price("3 комнаты, 5 этаж") is None


def test_clean_attrs():
    now = local_now()
    assert clean_attrs("rent", "flat", {"rooms": "2", "term": "daily", "students": 1, "x": 5}, now) == \
        {"rooms": 2, "term": "daily", "students": True}
    assert clean_attrs("rent", "room", {"rooms": 3}, now) == {}               # у комнаты комнат не бывает
    assert clean_attrs("sell", "auto", {"brand": " Toyota  Prado ", "year": 2012, "condition": "new"}, now) == \
        {"brand": "Toyota Prado", "year": 2012}
    assert clean_attrs("sell", "phones", {"condition": "used"}, now) == {"condition": "used"}
    assert clean_attrs("job", "vacancy", {"rooms": 2, "condition": "new"}, now) == {}
    for bad in ({"rooms": 0}, {"rooms": "много"}, {"rooms": 11}):
        with pytest.raises(ServiceError):
            clean_attrs("rent", "flat", bad, now)
    with pytest.raises(ServiceError):
        clean_attrs("sell", "auto", {"year": now.year + 5}, now)


async def test_migration_adds_columns(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path}/old.db"
    engine = make_engine(url)
    async with engine.begin() as conn:  # таблица объявлений из прошлой версии — без новых колонок
        await conn.execute(text(
            "CREATE TABLE listings (id INTEGER PRIMARY KEY, user_id BIGINT NOT NULL, category VARCHAR(16) NOT NULL,"
            " place VARCHAR(32) NOT NULL, title VARCHAR(80) NOT NULL, text TEXT NOT NULL, search TEXT NOT NULL,"
            " price INTEGER, currency VARCHAR(3) NOT NULL, show_phone BOOLEAN NOT NULL, status VARCHAR(16) NOT NULL,"
            " created_at DATETIME NOT NULL, expires_at DATETIME NOT NULL)"))
        await conn.execute(text(
            "INSERT INTO listings VALUES (1, 5, 'rent', 'dushanbe', 'Старое', '', 'старое', 100, 'TJS', 1,"
            " 'active', '2026-01-01 00:00:00', '2030-01-01 00:00:00')"))
    for _ in range(2):  # повторный запуск ничего не ломает
        await init_db(engine)
    async with make_sessionmaker(engine)() as s:
        x = await s.get(Listing, 1)
        assert x.title == "Старое" and x.views is None and x.bumped_at is None and x.subcat is None
        x.views, x.district = 3, "sino"
        await s.commit()
    await engine.dispose()


async def test_filters_sort_favorites_bump(session):
    now = local_now()
    seller = await person(session, SELLER, username="davlat")
    await person(session, BUYER)
    a = await create_listing(session, seller, ad(subcat="flat", district="sino", price=3000,
                                                 attrs={"rooms": 2}), now - timedelta(days=8))
    b = await create_listing(session, seller, ad(subcat="room", price=900), now - timedelta(days=1))
    c = await create_listing(session, seller, ad(category="sell", subcat="phones", title="iPhone 13",
                                                 price=None), now)
    session.add(Photo(name="p1.jpg", user_id=SELLER, listing_id=b.id, position=0, created_at=now))
    await session.flush()

    ids = lambda xs: [x.id for x in xs]  # noqa: E731
    assert ids(await search_listings(session, now)) == [c.id, b.id, a.id]
    assert ids(await search_listings(session, now, category="rent", subcat="flat")) == [a.id]
    assert ids(await search_listings(session, now, place="dushanbe", district="sino")) == [a.id]
    assert ids(await search_listings(session, now, price_min=1000)) == [a.id]
    assert ids(await search_listings(session, now, price_max=1000)) == [b.id]
    assert ids(await search_listings(session, now, with_photo=True)) == [b.id]
    assert ids(await search_listings(session, now, sort="cheap")) == [b.id, a.id, c.id]   # без цены — в конце
    assert ids(await search_listings(session, now, sort="expensive")) == [a.id, b.id, c.id]
    assert ids(await similar_listings(session, b, now)) == [a.id]

    # «Поднять»: раз в неделю — старое объявление снова первое
    with pytest.raises(ServiceError) as e:
        await bump_listing(session, b.id, SELLER, now)
    assert e.value.code == "too_early_bump"
    with pytest.raises(ServiceError):
        await bump_listing(session, a.id, BUYER, now)
    await bump_listing(session, a.id, SELLER, now + timedelta(seconds=1))
    assert ids(await search_listings(session, now))[0] == a.id

    # избранное и просмотры (свои и повторные не считаются)
    await set_favorite(session, BUYER, a.id, True, now)
    await set_favorite(session, BUYER, a.id, True, now)
    await set_favorite(session, BUYER, c.id, True, now)
    assert set(ids(await favorite_listings(session, BUYER, now))) == {a.id, c.id}
    await set_favorite(session, BUYER, c.id, False, now)
    assert ids(await favorite_listings(session, BUYER, now)) == [a.id]
    for uid in (BUYER, BUYER, SELLER, GUEST):
        await record_view(session, a, uid)
    await session.flush()
    assert a.views == 2


async def test_premoderation_and_mod_posting(session):
    now = local_now()
    seller = await person(session, SELLER)
    mod = await person(session, MOD)
    await set_moderator(session, MOD, True)
    assert await is_moderator(session, MOD, frozenset()) and not await is_moderator(session, SELLER, frozenset())

    x = await create_listing(session, seller, ad(), now, premod=True)
    assert x.status == "pending" and not await search_listings(session, now)
    await moderate(session, x.id, "approve", now)
    assert x.status == "active" and await search_listings(session, now)
    with pytest.raises(ServiceError):
        await moderate(session, x.id, "approve", now)
    # правка без проверки не проходит, правка модератора — проходит
    await update_listing(session, x.id, seller, ad(title="Сдаю комнату дёшево"), now, premod=True)
    assert x.status == "pending" and x.title == "Сдаю комнату дёшево"
    await moderate(session, x.id, "reject", now)
    assert x.status == "removed"

    # модератор подаёт за хозяина: без лимитов и проверки, с его именем и номером
    for i in range(6):
        y = await create_listing(session, mod, ad(title=f"Квартира {i}", contact_name="Фарход",
                                                  contact_phone="93 555 66 77"), now, mod=True, premod=True)
    assert y.status == "active" and y.by_mod and y.contact_phone == "+992935556677" and y.contact_name == "Фарход"
    with pytest.raises(ServiceError) as e:
        await create_listing(session, mod, ad(contact_name="Без номера"), now, mod=True)
    assert e.value.code == "bad_phone"
    # обычный пользователь контакт «за другого» указать не может
    z = await create_listing(session, seller, ad(contact_phone="+992935556677"), now)
    assert z.contact_phone is None
    # модератор правит чужое объявление — контакты автора не меняются
    await update_listing(session, z.id, mod, ad(title="Исправил заголовок", contact_phone="+992900000000"),
                         now, mod=True)
    assert z.title == "Исправил заголовок" and z.contact_phone is None
    with pytest.raises(ServiceError):
        await update_listing(session, z.id, await person(session, BUYER), ad(), now)


# ---------- бот ----------

@pytest_asyncio.fixture
async def bot_h(sessionmaker, tmp_path):
    set_app_url("https://pamirgo.example")
    harness = Harness(sessionmaker)
    harness.dp["media_dir"] = tmp_path
    harness.dp["sessionmaker"] = sessionmaker
    async with sessionmaker() as s, s.begin():
        await person(s, MOD, username="mod")
        await person(s, SELLER)
    yield harness
    set_app_url(None)
    for router in harness.dp.sub_routers:
        router._parent_router = None


async def test_launch_mode_and_features(bot_h):
    h = bot_h
    await h.send(GUEST, "/start")
    out = await h.press(GUEST, "lang:ru")  # раздел «Попутки» выключен — сразу кнопка приложения
    assert "объявления" in out[-1].text.lower() and out[-1].reply_markup.inline_keyboard[0][0].web_app
    out = await h.send(SELLER, "🚗 Создать поездку")
    assert "скоро" in " ".join(m.text for m in out).lower() or "объявления" in out[-1].text.lower()

    assert not await h.send(SELLER, "/features")       # не админ — молчим
    out = await h.send(ADMIN, "/features")
    assert "ft:rides" in h.buttons(out[-1])
    await h.press(ADMIN, "ft:rides")
    async with h.sessionmaker() as s:
        from pamirgo.board import features
        assert (await features(s))["rides"] is True
    out = await h.send(ADMIN, "/premod on")
    assert "включена" in out[-1].text


async def test_mod_commands_and_forward_draft(bot_h, monkeypatch):
    h = bot_h
    assert not await h.send(SELLER, f"/mod {SELLER}")     # назначает только админ
    out = await h.send(ADMIN, "/mod 123456")
    assert "нет" in out[-1].text.lower()
    out = await h.send(ADMIN, f"/mod {MOD}")
    assert "модератор" in out[-1].text
    out = await h.send(ADMIN, "/mods")
    assert str(MOD) in out[-1].text

    origin = MessageOriginUser(date=datetime.now(), sender_user=TgUser(id=55, is_bot=False, first_name="Фарход"))
    post = "Сдаю 2-комн. квартиру в Сино\n2500 сомони, звоните 93 123 45 67"
    out = await h.send(SELLER, post, forward_origin=origin)   # не модератор — просто подсказка
    assert "draft" not in str(h.buttons(out[-1]))
    out = await h.send(MOD, post, forward_origin=origin)
    assert "Черновик" in out[-1].text and "+992931234567" in out[-1].text
    async with h.sessionmaker() as s:
        x = (await s.execute(text("SELECT * FROM listings"))).mappings().one()
    assert x["status"] == "draft" and x["price"] == 2500 and x["contact_name"] == "Фарход"
    assert x["title"] == "Сдаю 2-комн. квартиру в Сино" and x["by_mod"]

    # альбом: подпись на втором фото, все фото — в один черновик
    async def fake_bytes(bot, message):
        return JPEG
    monkeypatch.setattr(moderation, "photo_bytes", fake_bytes)
    monkeypatch.setattr(moderation, "ALBUM_WAIT", 0.05)
    photo = [PhotoSize(file_id="f", file_unique_id="u", width=10, height=10)]
    await h.send(MOD, None, photo=photo, media_group_id="g1")
    await h.send(MOD, None, photo=photo, media_group_id="g1", caption="Продам iPhone 13, 4000 смн")
    await asyncio.gather(*list(moderation._tasks))
    async with h.sessionmaker() as s:
        rows = (await s.execute(text("SELECT id, title, price FROM listings ORDER BY id"))).all()
        n = (await s.execute(text(f"SELECT count(*) FROM photos WHERE listing_id={rows[-1][0]}"))).scalar()
    assert len(rows) == 2 and rows[-1][1:] == ("Продам iPhone 13, 4000 смн", 4000) and n == 2

    # одно фото без текста — тоже черновик
    out = await h.send(MOD, None, photo=photo)
    assert "Черновик" in out[-1].text and "Фото: 1" in out[-1].text


async def test_moderation_buttons(bot_h):
    h = bot_h
    async with h.sessionmaker() as s, s.begin():
        await set_moderator(s, MOD, True)
        seller = await s.get(User, SELLER)
        x = await create_listing(s, seller, ad(), local_now(), premod=True)
    assert not await h.press(SELLER, f"mdr:approve:{x.id}")
    out = await h.press(MOD, f"mdr:approve:{x.id}")
    assert any("опубликовано" in (m.text or "").lower() for m in out)
    assert any(m.chat_id == SELLER for m in out)       # автору пришло уведомление
    out = await h.press(MOD, f"mdr:reject:{x.id}")
    assert not any(m.chat_id == SELLER for m in out)


# ---------- приложение ----------

async def test_api_board_features(app):  # noqa: F811
    async with app.sessionmaker() as s, s.begin():
        await set_setting(s, "mods", str(MOD))
        await person(s, MOD, username="mod")
    r = await app.post("/api/board", json=ad(subcat="flat", district="sino", attrs={"rooms": 2, "term": "daily"},
                                             price=300), headers=h(SELLER))
    lid = (await r.json())["listing"]["id"]
    r = await app.post("/api/board", json=ad(category="sell", subcat="auto", title="Toyota Prado",
                                             attrs={"brand": "Toyota", "year": 2012}, price=200000),
                       headers=h(SELLER))
    lid2 = (await r.json())["listing"]["id"]

    items = (await (await app.get("/api/board?cat=rent&sub=flat&place=dushanbe&district=sino&max=500",
                                  headers=h(BUYER))).json())["items"]
    assert [x["id"] for x in items] == [lid]
    assert items[0]["tags"] == ["2-комн.", "посуточно"] and items[0]["price_text"].endswith("/сут")
    assert items[0]["where"] == "Душанбе, Сино"
    items = (await (await app.get("/api/board?sort=expensive", headers=h(BUYER))).json())["items"]
    assert [x["id"] for x in items] == [lid2, lid] and items[0]["tags"] == ["Toyota, 2012"]
    assert (await (await app.get("/api/board?photo=1", headers=h(BUYER))).json())["items"] == []

    # избранное, просмотры и звонки
    assert (await app.post(f"/api/board/{lid}/fav", json={"on": True}, headers=h(BUYER))).status == 200
    d = await (await app.get(f"/api/board/{lid}", headers=h(BUYER))).json()
    assert d["fav"] and [x["id"] for x in d["similar"]] == [] and not d["can_edit"] and "form" not in d
    await app.post(f"/api/board/{lid}/contact", headers=h(BUYER))
    favs = (await (await app.get("/api/favorites", headers=h(BUYER))).json())["items"]
    assert [x["id"] for x in favs] == [lid] and favs[0]["fav"]
    d = await (await app.get(f"/api/board/{lid}", headers=h(SELLER))).json()
    assert d["views"] == 1 and d["contacts"] == 1 and not d["can_bump"] and d["form"]["attrs"]["rooms"] == 2

    # правка и «Поднять»
    r = await app.put(f"/api/board/{lid}", json=ad(subcat="flat", title="Сдаю 2-комн. посуточно", price=350),
                      headers=h(SELLER))
    assert r.status == 200 and (await r.json())["listing"]["title"] == "Сдаю 2-комн. посуточно"
    assert (await app.put(f"/api/board/{lid}", json=ad(), headers=h(BUYER))).status == 404
    r = await app.post(f"/api/board/{lid}/bump", headers=h(SELLER))
    assert r.status == 400 and (await r.json())["error"] == "too_early_bump"
    assert (await app.post(f"/api/board/{lid}/bump", headers=h(MOD))).status == 200

    # панель модератора: обычному — нельзя
    for path in ("/api/mod", "/api/mod/listings"):
        assert (await app.get(path, headers=h(BUYER))).status == 403
    panel = await (await app.get("/api/mod", headers=h(MOD))).json()
    assert panel["stats"]["live"] == 2 and panel["stats"]["favorites"] == 1 and panel["premod"] is False
    boot = await (await app.get("/api/bootstrap", headers=h(MOD))).json()
    assert boot["board"]["mod"] and boot["board"]["features"] == {"rides": False, "parcels": False}
    assert not (await (await app.get("/api/bootstrap", headers=h(BUYER))).json())["board"]["mod"]

    # премодерация: новое объявление ждёт проверки, модераторы получают кнопки
    async with app.sessionmaker() as s, s.begin():
        await set_setting(s, "premod", "on")
    app.fake.calls.clear()
    r = await app.post("/api/board", json=ad(title="Продаю ковёр", category="sell"), headers=h(BUYER))
    lid3 = (await r.json())["listing"]["id"]
    assert (await r.json())["listing"]["status"] == "pending"
    sent = {c.chat_id for c in app.fake.calls if hasattr(c, "chat_id")}
    assert {MOD, ADMIN} <= sent
    assert (await app.get(f"/api/board/{lid3}", headers=h(SELLER))).status == 404
    assert [x["id"] for x in (await (await app.get("/api/mod", headers=h(MOD))).json())["pending"]] == [lid3]
    assert (await app.post(f"/api/board/{lid3}/approve", headers=h(BUYER))).status == 404
    assert (await app.post(f"/api/board/{lid3}/approve", headers=h(MOD))).status == 200
    assert (await app.get(f"/api/board/{lid3}", headers=h(SELLER))).status == 200

    # модератор подаёт за хозяина — покупатель видит номер хозяина и пометку
    r = await app.post("/api/board", json=ad(title="Квартира от хозяина", contact_name="Фарход",
                                             contact_phone="+992935556677"), headers=h(MOD))
    lid4 = (await r.json())["listing"]["id"]
    d = await (await app.get(f"/api/board/{lid4}", headers=h(BUYER))).json()
    assert d["contact"] == {"phone": "+992935556677", "username": None}
    assert d["author"]["name"] == "Фарход" and d["author"]["by_mod"]

    # скрыть и заблокировать
    assert (await app.post(f"/api/board/{lid2}/hide", headers=h(MOD))).status == 200
    assert (await app.get(f"/api/board/{lid2}", headers=h(BUYER))).status == 404
    assert (await app.post("/api/mod/ban", json={"user_id": ADMIN}, headers=h(MOD))).status == 400
    assert (await app.post("/api/mod/ban", json={"user_id": BUYER}, headers=h(SELLER))).status == 403
    assert (await app.post("/api/mod/ban", json={"user_id": BUYER}, headers=h(MOD))).status == 200
    assert (await app.get(f"/api/board/{lid3}", headers=h(SELLER))).status == 404
    found = (await (await app.get("/api/mod/listings?q=квартира", headers=h(MOD))).json())["items"]
    assert [x["id"] for x in found] == [lid4]


async def test_api_draft_publish(app):  # noqa: F811
    from pamirgo.board import create_draft
    async with app.sessionmaker() as s, s.begin():
        await set_setting(s, "mods", str(MOD))
        await person(s, MOD, username="mod")
        x = await create_draft(s, MOD, "Сдаю дом\nзвоните", [], local_now(), phone="+992931112233", price=5000)
    assert (await app.get(f"/api/board/{x.id}", headers=h(BUYER))).status == 404   # черновик видит только автор
    d = await (await app.get(f"/api/board/{x.id}", headers=h(MOD))).json()
    assert d["status"] == "draft" and d["form"]["category"] is None and d["form"]["contact_phone"] == "+992931112233"
    form = {**d["form"], "category": "rent", "subcat": "house", "place": "khorog", "photos": []}
    r = await app.put(f"/api/board/{x.id}", json=form, headers=h(MOD))
    assert r.status == 200 and (await r.json())["listing"]["status"] == "active"
    d = await (await app.get(f"/api/board/{x.id}", headers=h(BUYER))).json()
    assert d["contact"]["phone"] == "+992931112233" and d["price_text"].startswith("5000")
from pamirgo.ui import fmt_price
def test_fmt_price_groups_thousands():
    assert fmt_price("ru", 1500, "TJS") == "1500 смн"
    assert fmt_price("ru", 185000, "TJS") == "185 000 смн"
