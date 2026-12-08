"""Регистрация в приложении, подтверждение номера, профиль водителя и его поездки."""

from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from pamirgo.bot import make_bot
from pamirgo.timeutil import local_now
from pamirgo.webapp import make_webapp
from pamirgo.webapp.auth import sign_init_data
from tests.test_flows import FakeSession

TOKEN = "1:TEST"
DRIVER, PASSENGER = 100, 200


def h(uid):
    return {"X-Init-Data": sign_init_data({"id": uid, "first_name": f"U{uid}", "username": f"u{uid}"}, TOKEN)}


def contact(uid, phone="+992 93 123 45 67", owner=None):
    return sign_init_data({"user_id": owner or uid, "phone_number": phone, "first_name": "x"}, TOKEN,
                          field="contact")


@pytest.fixture
async def app(sessionmaker):
    fake = FakeSession()
    client = TestClient(TestServer(make_webapp(sessionmaker, make_bot(TOKEN, session=fake), TOKEN)))
    await client.start_server()
    client.fake = fake
    yield client
    await client.close()


PROFILE = {"car_model": "Toyota Prado", "car_color": "белый", "plate": "0101 ab 01", "seats": 4,
           "license_year": 2012}


async def make_person(app, uid, role="passenger", first="Давлат", last="Шарипов"):
    r = await app.post("/api/phone", json={"response": contact(uid)}, headers=h(uid))
    assert r.status == 200
    r = await app.put("/api/name", json={"first": first, "last": last}, headers=h(uid))
    assert r.status == 200
    if role == "passenger":
        r = await app.post("/api/register", json={"role": "passenger"}, headers=h(uid))
        assert r.status == 200
    return (await r.json())["account"]


async def make_driver(app, uid=DRIVER):
    await make_person(app, uid, role=None)
    r = await app.put("/api/driver", json=PROFILE, headers=h(uid))
    assert r.status == 200
    return (await r.json())["account"]


def trip_body(**kw):
    tomorrow = (local_now() + timedelta(days=1)).date().isoformat()
    return {"from": "dushanbe", "to": "khorog", "date": tomorrow, "time": "05:30", "seats": 3,
            "price": 450, "parcels": True, **kw}


async def test_onboarding_and_phone(app):
    boot = await (await app.get("/api/bootstrap", headers=h(PASSENGER))).json()
    assert boot["account"]["registered"] is False

    assert (await app.post("/api/register", json={"role": "boss"}, headers=h(PASSENGER))).status == 400
    # пассажиру тоже нужна регистрация: номер, имя и фамилия
    r = await app.post("/api/register", json={"role": "passenger"}, headers=h(PASSENGER))
    assert (await r.json())["error"] == "register_required"
    r = await app.put("/api/name", json={"first": "Саид", "last": "Мамадбеков"}, headers=h(PASSENGER))
    assert (await r.json())["error"] == "phone_required"

    # чужой контакт или поддельная подпись — не принимаем
    bad = await app.post("/api/phone", json={"response": contact(PASSENGER, owner=999)}, headers=h(PASSENGER))
    assert bad.status == 400
    forged = contact(PASSENGER).replace("hash=", "hash=0")
    assert (await app.post("/api/phone", json={"response": forged}, headers=h(PASSENGER))).status == 400

    r = await app.post("/api/phone", json={"response": contact(PASSENGER)}, headers=h(PASSENGER))
    acc = (await r.json())["account"]
    assert acc["phone_verified"] and acc["phone"] == "+992931234567" and not acc["registered"]

    for first, last in (("С", "Мамадбеков"), ("Саид1", "Мамадбеков"), ("Саид", "")):
        r = await app.put("/api/name", json={"first": first, "last": last}, headers=h(PASSENGER))
        assert (await r.json())["error"] == "bad_name"
    r = await app.put("/api/name", json={"first": " саид ", "last": "Мамадбеков-Шоев"}, headers=h(PASSENGER))
    assert (await r.json())["account"]["name"] == {"first": "Саид", "last": "Мамадбеков-Шоев"}
    r = await app.post("/api/register", json={"role": "passenger"}, headers=h(PASSENGER))
    assert (await r.json())["account"]["registered"] is True


async def test_driver_needs_phone_and_profile(app):
    r = await app.post("/api/register", json={"role": "driver"}, headers=h(DRIVER))
    assert (await r.json())["error"] == "register_required"
    r = await app.put("/api/driver", json=PROFILE, headers=h(DRIVER))
    assert (await r.json())["error"] == "register_required"
    r = await app.post("/api/trips", json=trip_body(), headers=h(DRIVER))
    assert r.status == 403

    acc = await make_driver(app)
    assert acc["driver"]["plate"] == "0101 AB 01"
    assert acc["registered"] and acc["role"] == "driver"
    r = await app.put("/api/driver", json={**PROFILE, "license_year": 1900}, headers=h(DRIVER))
    assert (await r.json())["error"] == "bad_year"

    # пассажир не может создать поездку
    await make_person(app, PASSENGER, first="Саид", last="Мамадбеков")
    r = await app.post("/api/trips", json=trip_body(), headers=h(PASSENGER))
    assert r.status == 403


async def test_create_manage_accept_cancel(app):
    await make_driver(app)
    past = (local_now() - timedelta(days=1)).date().isoformat()
    assert (await (await app.post("/api/trips", json=trip_body(date=past), headers=h(DRIVER))).json())["error"] == "bad_date"
    assert (await (await app.post("/api/trips", json=trip_body(to="dushanbe"), headers=h(DRIVER))).json())["error"] == "same_place"
    assert (await (await app.post("/api/trips", json=trip_body(price=0), headers=h(DRIVER))).json())["error"] == "bad_price"

    r = await app.post("/api/trips", json=trip_body(), headers=h(DRIVER))
    trip = (await r.json())["trip"]
    assert trip["time"] == "05:30" and trip["price_text"] == "450 смн"

    # пассажир видит машину, стаж и галочку, но не номер и не госномер
    await make_person(app, PASSENGER, first="Саид", last="Мамадбеков")
    d = await (await app.get(f"/api/trips/{trip['id']}", headers=h(PASSENGER))).json()
    assert d["car"] == "Toyota Prado, белый" and d["driver"]["verified"] is True
    assert d["driver"]["experience"].startswith("стаж ") and "лет" in d["driver"]["experience"]
    assert "0101" not in str(d) and "+992" not in str(d)

    await app.post(f"/api/trips/{trip['id']}/book", json={"seats": 2}, headers=h(PASSENGER))
    m = await (await app.get(f"/api/driver/trips/{trip['id']}", headers=h(DRIVER))).json()
    assert m["bookings"][0]["status"] == "pending" and m["bookings"][0]["name"] == "Саид М." and m["bookings"][0]["phone"] is None
    assert (await app.get(f"/api/driver/trips/{trip['id']}", headers=h(PASSENGER))).status == 404

    bid = m["bookings"][0]["id"]
    assert (await app.post(f"/api/driver/bookings/{bid}/accept", headers=h(PASSENGER))).status != 200
    app.fake.calls.clear()
    r = await app.post(f"/api/driver/bookings/{bid}/accept", headers=h(DRIVER))
    assert (await r.json()) == {"status": "confirmed", "seats_free": 1}
    msg = [c for c in app.fake.calls if getattr(c, "chat_id", None) == PASSENGER][0]
    assert "+992931234567" in msg.text and "0101 AB 01" in msg.text
    assert (await app.post(f"/api/driver/bookings/{bid}/accept", headers=h(DRIVER))).status == 409

    d = await (await app.get(f"/api/trips/{trip['id']}", headers=h(PASSENGER))).json()
    assert d["booking"]["plate"] == "0101 AB 01" and d["booking"]["phone"] == "+992931234567"

    app.fake.calls.clear()
    r = await app.post(f"/api/driver/trips/{trip['id']}/cancel", headers=h(DRIVER))
    assert (await r.json())["notified"] == 1
    assert any(getattr(c, "chat_id", None) == PASSENGER and "отменил поездку" in c.text for c in app.fake.calls)


async def test_settings(app):
    await app.post("/api/settings", json={"lang": "tg", "currency": "RUB"}, headers=h(PASSENGER))
    boot = await (await app.get("/api/bootstrap", headers=h(PASSENGER))).json()
    assert boot["me"]["lang"] == "tg" and boot["me"]["currency"] == "RUB"
    assert boot["strings"]["app.tab.home"] == "Асосӣ"


async def test_unfinished_driver_is_not_registered(app):
    """Баг: выбрал «Я водитель», нажал «Назад» — и попал на главную без регистрации."""
    acc = await (await app.post("/api/phone", json={"response": contact(DRIVER)}, headers=h(DRIVER))).json()
    assert acc["account"]["phone_verified"] and acc["account"]["registered"] is False

    boot = await (await app.get("/api/bootstrap", headers=h(DRIVER))).json()
    assert boot["account"]["registered"] is False and boot["account"]["role"] is None

    r = await app.put("/api/name", json={"first": "Давлат", "last": "Шарипов"}, headers=h(DRIVER))
    assert (await r.json())["account"]["registered"] is False   # роль ещё не выбрана

    # после машины — сразу водитель; переключение в пассажира и обратно без повторной регистрации
    r = await app.put("/api/driver", json=PROFILE, headers=h(DRIVER))
    assert (await r.json())["account"]["role"] == "driver"
    r = await app.post("/api/register", json={"role": "passenger"}, headers=h(DRIVER))
    assert (await r.json())["account"]["role"] == "passenger"
    r = await app.post("/api/register", json={"role": "driver"}, headers=h(DRIVER))
    assert (await r.json())["account"]["role"] == "driver"


async def test_legacy_incomplete_driver_chooses_again(app, sessionmaker):
    """Аккаунт, который старая версия успела пометить водителем без номера и машины."""
    from pamirgo.models import Account
    await app.get("/api/bootstrap", headers=h(DRIVER))
    async with sessionmaker() as session:
        session.add(Account(user_id=DRIVER, role="driver"))
        await session.commit()
    boot = await (await app.get("/api/bootstrap", headers=h(DRIVER))).json()
    assert boot["account"]["registered"] is False
    assert (await app.post("/api/trips", json=trip_body(), headers=h(DRIVER))).status == 403


async def test_driver_manages_own_trip_in_passenger_mode(app):
    await make_driver(app)
    trip = (await (await app.post("/api/trips", json=trip_body(), headers=h(DRIVER))).json())["trip"]
    await make_person(app, PASSENGER, first="Саид", last="Мамадбеков")
    await app.post(f"/api/trips/{trip['id']}/book", json={"seats": 1}, headers=h(PASSENGER))
    await app.post("/api/register", json={"role": "passenger"}, headers=h(DRIVER))
    m = await (await app.get(f"/api/driver/trips/{trip['id']}", headers=h(DRIVER))).json()
    r = await app.post(f"/api/driver/bookings/{m['bookings'][0]['id']}/accept", headers=h(DRIVER))
    assert r.status == 200
