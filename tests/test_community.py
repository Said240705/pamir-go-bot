"""Рейтинг и отзывы, подписки на маршрут, напоминание перед выездом и просьба оценить."""

from datetime import timedelta

import pytest
from aiogram.methods import SendMessage
from aiohttp.test_utils import TestClient, TestServer

from pamirgo.bot import make_bot
from pamirgo.community import rating
from pamirgo.jobs import send_reminders, send_review_prompts
from pamirgo.links import set_app_url
from pamirgo.models import Booking
from pamirgo.services import create_trip, get_or_create_user, register, save_identity, verify_phone
from pamirgo.timeutil import local_now
from pamirgo.webapp import make_webapp
from pamirgo.webapp.auth import sign_init_data
from tests.test_flows import FakeSession

TOKEN = "1:TEST"
DRIVER, P1, P2, P3 = 100, 201, 202, 203


def h(uid):
    return {"X-Init-Data": sign_init_data({"id": uid, "first_name": f"U{uid}"}, TOKEN)}


async def people(s):
    for uid in (DRIVER, P1, P2, P3):
        u = await get_or_create_user(s, uid, f"U{uid}", None)
        await verify_phone(s, u, f"+99290000{uid:04d}")
        await save_identity(s, uid, "Имя", f"Фамилия{'абвг'[uid % 4]}")
        await register(s, uid, "passenger")


async def trip_with(s, hours_from_now, passengers, status="confirmed", base=None):
    base = base or local_now()
    trip = await create_trip(s, driver_id=DRIVER, from_place="dushanbe", to_place="khorog",
                             depart_at=(base + timedelta(hours=hours_from_now)).replace(second=0, microsecond=0),
                             car="Prado", seats=4, price=450, currency="TJS", takes_parcels=False,
                             phone="+992931234567")
    bookings = []
    for uid in passengers:
        b = Booking(trip_id=trip.id, passenger_id=uid, seats=1, status=status)
        s.add(b)
        bookings.append(b)
    await s.flush()
    return trip, bookings


@pytest.fixture
async def app(sessionmaker):
    fake = FakeSession()
    client = TestClient(TestServer(make_webapp(sessionmaker, make_bot(TOKEN, session=fake), TOKEN)))
    await client.start_server()
    client.fake, client.sm = fake, sessionmaker
    async with sessionmaker() as s, s.begin():
        await people(s)
    yield client
    await client.close()


async def test_reviews_both_ways_and_rating(app):
    async with app.sm() as s, s.begin():
        _, early = await trip_with(s, 1, [P1])                 # ещё не поехали
        _, done = await trip_with(s, -8, [P1, P2, P3])          # поездка прошла
    early_id, ids = early[0].id, [b.id for b in done]

    items = (await (await app.get("/api/reviews", headers=h(P1))).json())["items"]
    assert [i["booking_id"] for i in items] == [ids[0]] and items[0]["role"] == "driver"
    driver_items = (await (await app.get("/api/reviews", headers=h(DRIVER))).json())["items"]
    assert {i["booking_id"] for i in driver_items} == set(ids) and driver_items[0]["role"] == "passenger"

    post = lambda uid, **kw: app.post("/api/reviews", json=kw, headers=h(uid))  # noqa: E731
    assert (await (await post(P1, booking_id=early_id, stars=5)).json())["error"] == "too_early"
    assert (await (await post(P1, booking_id=ids[0], stars=9)).json())["error"] == "bad_stars"
    assert (await post(P2, booking_id=ids[0], stars=5)).status == 404           # чужая бронь
    assert (await post(P1, booking_id=ids[0], stars=5, text="Отлично, " * 40)).status == 200
    assert (await (await post(P1, booking_id=ids[0], stars=4)).json())["error"] == "reviewed"
    assert (await (await app.get("/api/reviews", headers=h(P1))).json())["items"] == []

    # меньше трёх оценок — «Новый»
    async with app.sm() as s:
        assert (await rating(s, DRIVER, "driver")).avg is None
    await post(P2, booking_id=ids[1], stars=4)
    await post(P3, booking_id=ids[2], stars=4)
    async with app.sm() as s:
        r = await rating(s, DRIVER, "driver")
        assert (r.avg, r.count) == (4.3, 3)

    # водитель оценивает пассажиров; «не пришёл» = 1 звезда и отметка
    await post(DRIVER, booking_id=ids[0], stars=5)
    assert (await post(DRIVER, booking_id=ids[1], no_show=True)).status == 200
    async with app.sm() as s:
        r = await rating(s, P2, "passenger")
        assert r.no_show == 1 and r.count == 1 and r.avg is None

    # рейтинг и отзывы видны пассажирам в карточке поездки
    async with app.sm() as s, s.begin():
        future, _ = await trip_with(s, 24, [])
    d = await (await app.get(f"/api/trips/{future.id}", headers=h(P1))).json()
    assert d["driver"]["rating"]["avg"] == 4.3 and d["driver"]["rating"]["text"] == "★ 4,3 · 3 оценки"
    assert len(d["driver"]["reviews"][0]["text"]) == 200
    found = await (await app.get("/api/trips?from=dushanbe&to=khorog", headers=h(P1))).json()
    assert found["trips"][0]["rating"]["count"] == 3


async def test_route_alert_fires_once(app):
    tomorrow = (local_now() + timedelta(days=1)).date()
    body = {"from": "khorog", "to": "dushanbe", "date": tomorrow.isoformat()}
    r = await app.post("/api/alerts", json=body, headers=h(P1))
    assert r.status == 200
    assert (await (await app.post("/api/alerts", json={**body, "date": "2000-01-01"}, headers=h(P1))).json())["error"] == "bad_date"
    await app.post("/api/alerts", json=body, headers=h(P1))  # повтор не создаёт дубль
    assert len((await (await app.get("/api/alerts", headers=h(P1))).json())["items"]) == 1

    # водитель публикует поездку из приложения
    await app.put("/api/driver", json={"car_model": "Prado", "car_color": "белый", "plate": "0101AB01",
                                       "seats": 4, "license_year": 2010}, headers=h(DRIVER))
    trip = {"from": "khorog", "to": "dushanbe", "date": tomorrow.isoformat(), "time": "06:00", "seats": 3,
            "price": 450, "parcels": False}
    app.fake.calls.clear()
    assert (await app.post("/api/trips", json=trip, headers=h(DRIVER))).status == 200
    sent = [c for c in app.fake.calls if isinstance(c, SendMessage) and c.chat_id == P1]
    assert len(sent) == 1 and "Появилась поездка" in sent[0].text
    assert (await (await app.get("/api/alerts", headers=h(P1))).json())["items"] == []

    app.fake.calls.clear()
    await app.post("/api/trips", json={**trip, "time": "07:00"}, headers=h(DRIVER))
    assert not [c for c in app.fake.calls if isinstance(c, SendMessage) and c.chat_id == P1]

    # больше пяти ждать нельзя; удаление
    for d in range(2, 8):
        r = await app.post("/api/alerts", json={**body, "date": (tomorrow + timedelta(days=d)).isoformat()}, headers=h(P2))
    assert (await r.json())["error"] == "too_many_alerts"
    first = (await (await app.get("/api/alerts", headers=h(P2))).json())["items"][0]["id"]
    assert (await app.delete(f"/api/alerts/{first}", headers=h(P1))).status == 404
    assert (await app.delete(f"/api/alerts/{first}", headers=h(P2))).status == 200


async def test_reminder_and_review_prompt_sent_once(sessionmaker):
    fake = FakeSession()
    bot = make_bot(TOKEN, session=fake)
    noon = local_now().replace(hour=12, minute=0, second=0, microsecond=0)
    async with sessionmaker() as s, s.begin():
        await people(s)
        await trip_with(s, 10, [P1], base=noon)                     # через 10 часов — напомнить
        await trip_with(s, 30, [P2], base=noon)                     # послезавтра — рано
        await trip_with(s, 10, [P3], status="pending", base=noon)   # не подтверждена — не напоминаем
        await trip_with(s, -8, [P2], base=noon)                     # прошла — попросить оценку
    set_app_url("https://example.org")
    try:
        async with sessionmaker() as s, s.begin():
            assert await send_reminders(bot, s, noon.replace(hour=23)) == 0      # ночью не пишем
            assert await send_review_prompts(bot, s, noon.replace(hour=23)) == 0
        async with sessionmaker() as s, s.begin():
            assert await send_reminders(bot, s, noon) == 1
            assert await send_review_prompts(bot, s, noon) == 2
        async with sessionmaker() as s, s.begin():                          # второй раз не шлём
            assert await send_reminders(bot, s, noon) == 0
            assert await send_review_prompts(bot, s, noon) == 0
    finally:
        set_app_url(None)
    texts = {c.chat_id: c for c in fake.calls if isinstance(c, SendMessage)}
    assert "Напоминание" in texts[P1].text and P3 not in texts
    assert "Оцените водителя" in texts[P2].text and "Оцените пассажиров" in texts[DRIVER].text
    data = [b.callback_data for b in texts[P1].reply_markup.inline_keyboard[0]]
    assert data[0].startswith("rm:ok:") and data[1].startswith("rm:no:")
    assert texts[P2].reply_markup.inline_keyboard[0][0].web_app.url == "https://example.org/?screen=reviews"
