"""HTTP API для Mini App. Та же бизнес-логика, что у бота (services.py), и те же уведомления."""

import logging
from datetime import datetime

from aiogram import Bot
from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ..events import booking_cancelled, booking_requested
from ..handlers.common import greeting_key
from ..i18n import DEFAULT_LANG, LANGUAGES, t
from ..models import Trip, User
from ..places import MAIN_ROUTE, MAIN_SEGMENTS, OTHER_SEGMENTS, PLACES, SEGMENTS, travel_hours
from ..services import (
    ServiceError, active_booking, get_or_create_user, cancel_booking, count_driver_trips, count_open_parcels,
    count_upcoming_trips, driver_trips, is_stale, latest_reports, passenger_bookings,
    request_booking, search_trips, segment_reports, trip_bookings, upcoming_trips,
)
from ..timeutil import local_now
from ..ui import ago, day_label, fmt_price, fmt_time, plural
from .auth import check_init_data

log = logging.getLogger(__name__)
PAGE = 20
# Ключи переводов, которые нужны приложению целиком.
STRING_PREFIXES = ("app.", "place.", "seg.", "road.word.", "road.status.", "bk.err.", "bk.status.")

BOT = web.AppKey("bot", Bot)
TOKEN = web.AppKey("token", str)
SESSIONMAKER = web.AppKey("sessionmaker", async_sessionmaker)
SESSION = web.RequestKey("session", AsyncSession)
USER = web.RequestKey("user", User)
LANG = web.RequestKey("lang", str)


def _json_error(code: str, status: int) -> web.HTTPException:
    cls = {400: web.HTTPBadRequest, 401: web.HTTPUnauthorized, 403: web.HTTPForbidden,
           404: web.HTTPNotFound, 409: web.HTTPConflict}[status]
    return cls(text=f'{{"error":"{code}"}}', content_type="application/json")


@web.middleware
async def auth_middleware(request: web.Request, handler):
    """Проверяем подпись Telegram, открываем транзакцию и загружаем пользователя."""
    if not request.path.startswith("/api/"):
        return await handler(request)
    tg_user = check_init_data(request.headers.get("X-Init-Data", ""), request.app[TOKEN])
    if tg_user is None:
        raise _json_error("auth", 401)
    name = " ".join(x for x in (tg_user.get("first_name"), tg_user.get("last_name")) if x)
    async with request.app[SESSIONMAKER]() as session:
        async with session.begin():
            user = await get_or_create_user(session, int(tg_user["id"]), name, tg_user.get("username"))
            if user.is_banned:
                raise _json_error("banned", 403)
            if user.lang is None:  # язык ещё не выбран в боте — берём язык Telegram
                user.lang = "tg" if tg_user.get("language_code") == "tg" else DEFAULT_LANG
            request[SESSION], request[USER], request[LANG] = session, user, user.lang
            return await handler(request)


# ---------- сериализация ----------

def trip_json(lang: str, trip: Trip, today) -> dict:
    return {
        "id": trip.id, "from": trip.from_place, "to": trip.to_place,
        "day": day_label(lang, trip.depart_at, today), "time": fmt_time(trip.depart_at),
        "date": trip.depart_at.strftime("%Y-%m-%d"),
        "seats_free": trip.seats_free, "seats_text": plural(lang, trip.seats_free, "seat"),
        "price": trip.price, "price_text": fmt_price(lang, trip.price, trip.currency),
        "hours": travel_hours(trip.from_place, trip.to_place), "parcels": trip.takes_parcels,
    }


def road_json(lang: str, latest: dict, now: datetime) -> dict:
    out = {}
    for seg in SEGMENTS:
        r = latest.get(seg)
        if r is None:
            out[seg] = {"status": None}
            continue
        out[seg] = {"status": r.status, "stale": is_stale(r, now), "ago": ago(lang, r.created_at, now),
                    "comment": r.comment or ""}
    return out


def strings(lang: str) -> dict:
    keys = [k for k in LANGUAGES[DEFAULT_LANG] if k.startswith(STRING_PREFIXES)]
    return {k: t(lang, k) for k in keys}


# ---------- обработчики ----------

async def bootstrap(request: web.Request) -> web.Response:
    session: AsyncSession = request[SESSION]
    user: User = request[USER]
    lang = request[LANG]
    now = local_now()
    me = await request.app[BOT].me()
    return web.json_response({
        "me": {"id": user.id, "name": (user.name or "").split(" ")[0], "lang": lang},
        "greeting": t(lang, greeting_key(now.hour)),
        "bot": me.username,
        "strings": strings(lang),
        "places": PLACES, "main_route": MAIN_ROUTE,
        "main_segments": MAIN_SEGMENTS, "other_segments": OTHER_SEGMENTS,
        "road": road_json(lang, await latest_reports(session), now),
        "stats": {"trips": await count_upcoming_trips(session, now),
                  "parcels": await count_open_parcels(session, now.date())},
        "upcoming": [trip_json(lang, tr, now.date()) for tr in await upcoming_trips(session, now)],
    })


async def trips(request: web.Request) -> web.Response:
    q = request.query
    frm, to, when = q.get("from"), q.get("to"), q.get("days", "all")
    if frm not in PLACES or to not in PLACES or frm == to:
        raise _json_error("bad_route", 400)
    days = None if when == "all" else int(when) if when in ("0", "1", "3") else None
    offset = int(q["offset"]) if q.get("offset", "").isdigit() else 0
    now = local_now()
    found = await search_trips(request[SESSION], frm, to, now, days, limit=PAGE + 1, offset=offset)
    return web.json_response({
        "trips": [trip_json(request[LANG], tr, now.date()) for tr in found[:PAGE]],
        "more": len(found) > PAGE,
    })


async def get_trip(request: web.Request, trip_id: str) -> Trip:
    if not trip_id.isdigit():
        raise _json_error("not_found", 404)
    trip = await request[SESSION].get(Trip, int(trip_id))
    if trip is None or trip.status != "active":
        raise _json_error("not_found", 404)
    return trip


async def trip_detail(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    trip = await get_trip(request, request.match_info["id"])
    driver = await session.get(User, trip.driver_id)
    n = await count_driver_trips(session, driver.id)
    booking = await active_booking(session, trip.id, user.id)
    data = trip_json(lang, trip, local_now().date())
    data.update({
        "car": trip.car, "seats_total": trip.seats_total, "own": trip.driver_id == user.id,
        "driver": {"name": (driver.name or "—").split(" ")[0], "trips": n,
                   "badge": t(lang, "app.driver_new") if n < 2 else plural(lang, n, "trip")},
        "booking": None if booking is None else {
            "id": booking.id, "status": booking.status, "seats": booking.seats,
            # телефон водителя — только после подтверждения брони
            "phone": trip.phone if booking.status == "confirmed" else None},
    })
    return web.json_response(data)


async def book(request: web.Request) -> web.Response:
    session, user = request[SESSION], request[USER]
    trip = await get_trip(request, request.match_info["id"])
    try:
        seats = int((await request.json()).get("seats", 0))
    except (ValueError, TypeError, AttributeError):
        raise _json_error("no_seats", 400)
    try:
        booking, trip = await request_booking(session, trip.id, user.id, seats, local_now())
    except ServiceError as e:
        raise _json_error(e.code, 409)
    await booking_requested(request.app[BOT], session, user, booking, trip)
    return web.json_response({"id": booking.id, "status": booking.status})


async def road_segment(request: web.Request) -> web.Response:
    seg = request.match_info["seg"]
    if seg not in SEGMENTS:
        raise _json_error("not_found", 404)
    now, lang = local_now(), request[LANG]
    reports = await segment_reports(request[SESSION], seg)
    return web.json_response({"reports": [
        {"status": r.status, "ago": ago(lang, r.created_at, now), "stale": is_stale(r, now),
         "comment": r.comment or "", "photo": bool(r.photo_file_id)} for r in reports]})


async def my(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    now = local_now()
    bookings = []
    for b, trip in await passenger_bookings(session, user.id, now):
        bookings.append({"id": b.id, "status": b.status, "seats": b.seats,
                         "phone": trip.phone if b.status == "confirmed" else None,
                         "trip": trip_json(lang, trip, now.date())})
    own = []
    for trip in await driver_trips(session, user.id, now):
        rows = await trip_bookings(session, trip.id)
        own.append({"trip": trip_json(lang, trip, now.date()),
                    "pending": sum(b.status == "pending" for b, _ in rows),
                    "confirmed": sum(b.seats for b, _ in rows if b.status == "confirmed")})
    return web.json_response({"bookings": bookings, "trips": own})


async def cancel(request: web.Request) -> web.Response:
    session, user = request[SESSION], request[USER]
    booking_id = request.match_info["id"]
    if not booking_id.isdigit():
        raise _json_error("not_found", 404)
    try:
        booking, trip = await cancel_booking(session, int(booking_id), user.id)
    except ServiceError:
        raise _json_error("already", 409)
    await booking_cancelled(request.app[BOT], session, user, booking, trip)
    return web.json_response({"ok": True})


def setup_routes(app: web.Application) -> None:
    app.router.add_get("/api/bootstrap", bootstrap)
    app.router.add_get("/api/trips", trips)
    app.router.add_get("/api/trips/{id}", trip_detail)
    app.router.add_post("/api/trips/{id}/book", book)
    app.router.add_get("/api/road/{seg}", road_segment)
    app.router.add_get("/api/my", my)
    app.router.add_post("/api/bookings/{id}/cancel", cancel)
