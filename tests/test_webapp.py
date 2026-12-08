"""Mini App: проверка подписи Telegram и API поверх той же базы, что у бота."""

import time
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from pamirgo.bot import make_bot
from pamirgo.models import Trip, User
from pamirgo.services import add_report, create_trip, get_or_create_user, register, save_identity, verify_phone
from pamirgo.timeutil import local_now
from pamirgo.webapp import make_webapp
from pamirgo.webapp.auth import check_init_data, sign_init_data
from tests.test_flows import FakeSession

TOKEN = "1:TEST"
DRIVER, PASSENGER = 100, 200


def user(uid, **kw):
    return {"id": uid, "first_name": f"U{uid}", "username": f"u{uid}", **kw}


def test_init_data_signature():
    data = sign_init_data(user(5), TOKEN)
    assert check_init_data(data, TOKEN)["id"] == 5
    assert check_init_data(data, "2:OTHER") is None            # чужой токен
    assert check_init_data(data.replace("U5", "U6"), TOKEN) is None  # подмена данных
    old = sign_init_data(user(5), TOKEN, auth_date=int(time.time()) - 2 * 86400)
    assert check_init_data(old, TOKEN) is None                  # устарело
    assert check_init_data("", TOKEN) is None


@pytest.fixture
async def app(sessionmaker):
    fake = FakeSession()
    bot = make_bot(TOKEN, session=fake)
    async with sessionmaker() as s, s.begin():
        for uid, first, last in ((DRIVER, "Давлат", "Шарипов"), (PASSENGER, "Саид", "Мамадбеков")):
            u = await get_or_create_user(s, uid, f"U{uid}", f"u{uid}")
            await verify_phone(s, u, f"+99290000{uid:04d}")
            await save_identity(s, uid, first, last)
            await register(s, uid, "passenger")
        trip = await create_trip(
            s, driver_id=DRIVER, from_place="dushanbe", to_place="khorog",
            depart_at=(local_now() + timedelta(days=1)).replace(hour=5, minute=0),
            car="Prado, белый", seats=3, price=450, currency="TJS", takes_parcels=True,
            phone="+992931234567")
        await add_report(s, user_id=DRIVER, segment="kalaikhumb_rushan", status="closed",
                         photo_file_id=None, comment="Сель", now=local_now())
    client = TestClient(TestServer(make_webapp(sessionmaker, bot, TOKEN)))
    await client.start_server()
    client.fake, client.trip_id, client.sessionmaker = fake, trip.id, sessionmaker
    yield client
    await client.close()


def h(uid, **kw):
    return {"X-Init-Data": sign_init_data(user(uid, **kw), TOKEN)}


async def test_requires_telegram_signature(app):
    assert (await app.get("/api/bootstrap")).status == 401
    assert (await app.get("/api/bootstrap", headers={"X-Init-Data": "user=%7B%22id%22%3A1%7D&hash=x"})).status == 401
    assert (await app.get("/")).status == 200          # сама страница открыта
    assert (await app.get("/healthz")).status == 200


async def test_bootstrap(app):
    r = await app.get("/api/bootstrap", headers=h(PASSENGER, language_code="ru"))
    data = await r.json()
    assert r.status == 200
    assert data["bot"] == "PamirGoo_bot" and data["me"]["name"] == f"U{PASSENGER}"
    assert data["strings"]["place.khorog"] == "Хорог" and "app.book" in data["strings"]
    assert data["road"]["kalaikhumb_rushan"]["status"] == "closed"
    assert data["road"]["rushan_khorog"] == {"status": None}
    assert data["stats"]["trips"] == 1 and data["upcoming"][0]["price_text"] == "450 смн"


async def test_search_book_cancel_and_phone_privacy(app):
    tid = app.trip_id
    r = await app.get("/api/trips?from=dushanbe&to=khorog&days=1", headers=h(PASSENGER))
    assert [t["id"] for t in (await r.json())["trips"]] == [tid]
    assert (await app.get("/api/trips?from=dushanbe&to=dushanbe", headers=h(PASSENGER))).status == 400

    detail = await (await app.get(f"/api/trips/{tid}", headers=h(PASSENGER))).json()
    assert detail["booking"] is None
    assert "+992" not in str(detail)                     # телефон скрыт до подтверждения
    assert detail["driver"]["name"] == "Давлат Ш." and detail["hours"] == 14   # фамилия — после брони
    assert detail["driver"]["rating"]["text"] == "Новый"

    # без регистрации бронировать нельзя
    r = await app.post(f"/api/trips/{tid}/book", json={"seats": 1}, headers=h(300))
    assert r.status == 403 and (await r.json())["error"] == "register_required"

    r = await app.post(f"/api/trips/{tid}/book", json={"seats": 2}, headers=h(PASSENGER))
    assert r.status == 200
    note = [c for c in app.fake.calls if getattr(c, "chat_id", None) == DRIVER]
    assert note and "Новая бронь" in note[0].text           # водитель получил то же, что из бота
    buttons = [b.callback_data for row in note[0].reply_markup.inline_keyboard for b in row]
    assert buttons[0].startswith("bka:")

    r = await app.post(f"/api/trips/{tid}/book", json={"seats": 1}, headers=h(PASSENGER))
    assert r.status == 409 and (await r.json())["error"] == "duplicate"
    r = await app.post(f"/api/trips/{tid}/book", json={"seats": 1}, headers=h(DRIVER))
    assert (await r.json())["error"] == "own"

    my = await (await app.get("/api/my", headers=h(PASSENGER))).json()
    assert my["bookings"][0]["status"] == "pending" and my["bookings"][0]["phone"] is None
    drv = await (await app.get("/api/my", headers=h(DRIVER))).json()
    assert drv["trips"][0]["pending"] == 1

    # водитель подтвердил (в боте) — телефон появляется
    async with app.sessionmaker() as s, s.begin():
        from pamirgo.services import confirm_booking
        await confirm_booking(s, my["bookings"][0]["id"], DRIVER)
    detail = await (await app.get(f"/api/trips/{tid}", headers=h(PASSENGER))).json()
    assert detail["booking"]["phone"] == "+992931234567" and detail["driver"]["name"] == "Давлат Шарипов"

    app.fake.calls.clear()
    bid = my["bookings"][0]["id"]
    assert (await app.post(f"/api/bookings/{bid}/cancel", headers=h(DRIVER))).status == 409  # не своя
    assert (await app.post(f"/api/bookings/{bid}/cancel", headers=h(PASSENGER))).status == 200
    assert any("отменил" in c.text for c in app.fake.calls if getattr(c, "chat_id", None) == DRIVER)
    async with app.sessionmaker() as s:
        assert (await s.get(Trip, tid)).seats_free == 3


async def test_road_segment_and_ban(app):
    data = await (await app.get("/api/road/kalaikhumb_rushan", headers=h(PASSENGER))).json()
    assert data["reports"][0]["comment"] == "Сель" and data["reports"][0]["photo"] is False
    assert (await app.get("/api/road/nope", headers=h(PASSENGER))).status == 404

    async with app.sessionmaker() as s, s.begin():
        (await s.get(User, DRIVER)).is_banned = True
    assert (await app.get("/api/bootstrap", headers=h(DRIVER))).status == 403
    # поездки забаненного водителя не видны
    r = await app.get("/api/trips?from=dushanbe&to=khorog", headers=h(PASSENGER))
    assert (await r.json())["trips"] == []
