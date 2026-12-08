"""API регистрации, профиля водителя и управления поездками из приложения."""

from datetime import datetime

from aiohttp import web

from ..events import booking_confirmed, booking_rejected, trip_cancelled, trip_published
from ..handlers.trip_create import normalize_phone
from ..i18n import LANGUAGES
from ..models import Account, Identity, Trip
from ..places import CURRENCIES, PLACES
from ..services import (
    ServiceError, cancel_trip, confirm_booking, count_parcels_on_route, driver_ready, full_name, publish_trip,
    register, registration, reject_booking, save_driver_profile, save_identity, short_name, trip_bookings,
    verify_phone,
)
from ..timeutil import local_now
from ..community import ratings
from .api import BOT, LANG, SESSION, TOKEN, USER, _json_error, account_json, rating_json, trip_json
from .auth import check_contact


async def body(request: web.Request) -> dict:
    try:
        data = await request.json()
    except ValueError:
        raise _json_error("bad_request", 400)
    if not isinstance(data, dict):
        raise _json_error("bad_request", 400)
    return data


def as_int(value, code: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise _json_error(code, 400)


async def ok_account(request: web.Request) -> web.Response:
    return web.json_response({"account": await account_json(request[SESSION], request[USER])})


async def require_driver(request: web.Request) -> Account:
    account, identity, profile = await registration(request[SESSION], request[USER].id)
    if account is None or account.role != "driver" or not driver_ready(account, identity, profile):
        raise _json_error("not_driver", 403)
    return account


# ---------- регистрация и настройки ----------

async def register_role(request: web.Request) -> web.Response:
    role = (await body(request)).get("role")
    try:
        await register(request[SESSION], request[USER].id, role)
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return await ok_account(request)


async def phone(request: web.Request) -> web.Response:
    """Ответ Telegram.WebApp.requestContact, подписанный Telegram. Чужой номер не примем."""
    contact = check_contact((await body(request)).get("response", ""), request.app[TOKEN])
    user = request[USER]
    if contact is None or int(contact["user_id"]) != user.id:
        raise _json_error("contact", 400)
    number = normalize_phone(str(contact.get("phone_number", "")))
    if number is None:
        raise _json_error("contact", 400)
    await verify_phone(request[SESSION], user, number)
    return await ok_account(request)


async def account(request: web.Request) -> web.Response:
    """Для опроса после requestContact: номер мог прийти через бота."""
    return await ok_account(request)


async def name(request: web.Request) -> web.Response:
    data = await body(request)
    try:
        await save_identity(request[SESSION], request[USER].id, str(data.get("first", "")), str(data.get("last", "")))
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return await ok_account(request)


async def driver_profile(request: web.Request) -> web.Response:
    data = await body(request)
    try:
        await save_driver_profile(
            request[SESSION], request[USER].id,
            car_model=str(data.get("car_model", "")), car_color=str(data.get("car_color", "")),
            plate=str(data.get("plate", "")), seats=as_int(data.get("seats"), "bad_seats"),
            license_year=as_int(data.get("license_year"), "bad_year"), today=local_now().date())
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return await ok_account(request)


async def settings(request: web.Request) -> web.Response:
    data, user = await body(request), request[USER]
    if data.get("lang") in LANGUAGES:
        user.lang = data["lang"]
    if data.get("currency") in CURRENCIES:
        user.currency = data["currency"]
    return web.json_response({"ok": True})


# ---------- поездки водителя ----------

async def create(request: web.Request) -> web.Response:
    await require_driver(request)
    data, session, user = await body(request), request[SESSION], request[USER]
    frm, to = data.get("from"), data.get("to")
    if frm not in PLACES or to not in PLACES or frm == to:
        raise _json_error("same_place", 400)
    try:
        depart_at = datetime.fromisoformat(f"{data.get('date')}T{data.get('time')}")
    except (TypeError, ValueError):
        raise _json_error("bad_date", 400)
    now = local_now()
    try:
        trip = await publish_trip(
            session, user, from_place=frm, to_place=to, depart_at=depart_at.replace(second=0, microsecond=0),
            seats=as_int(data.get("seats"), "bad_seats"), price=as_int(data.get("price"), "bad_price"),
            takes_parcels=bool(data.get("parcels")), now=now)
    except ServiceError as e:
        raise _json_error(e.code, 400)
    await trip_published(request.app[BOT], session, trip)
    parcels = await count_parcels_on_route(session, frm, to, now.date()) if trip.takes_parcels else 0
    return web.json_response({"trip": trip_json(request[LANG], trip, now.date()), "parcels_on_route": parcels})


async def own_trip(request: web.Request) -> Trip:
    trip_id = request.match_info["id"]
    trip = await request[SESSION].get(Trip, int(trip_id)) if trip_id.isdigit() else None
    if trip is None or trip.driver_id != request[USER].id or trip.status != "active":
        raise _json_error("not_found", 404)
    return trip


async def manage_trip(request: web.Request) -> web.Response:
    """Поездка глазами водителя: заявки и пассажиры. Имена — только тем, кто забронировал."""
    trip = await own_trip(request)
    session, lang = request[SESSION], request[LANG]
    rows = await trip_bookings(session, trip.id)
    rs = await ratings(session, [u.id for _, u in rows], "passenger")
    out = []
    for b, u in rows:
        identity = await session.get(Identity, u.id)
        confirmed = b.status == "confirmed"  # имя полностью и телефон — после подтверждения
        out.append({"id": b.id, "status": b.status, "seats": b.seats,
                    "name": full_name(identity, u) if confirmed else short_name(identity, u),
                    "username": u.username if confirmed else None,
                    "phone": u.phone if confirmed else None,
                    "rating": rating_json(lang, rs[u.id])})
    data = trip_json(lang, trip, local_now().date())
    data.update({"car": trip.car, "seats_total": trip.seats_total, "bookings": out})
    return web.json_response(data)


async def answer_booking(request: web.Request) -> web.Response:
    # Режим не проверяем: свои поездки водитель ведёт, даже если переключился в «Пассажир».
    session, user, bot = request[SESSION], request[USER], request.app[BOT]
    booking_id = request.match_info["id"]
    if not booking_id.isdigit():
        raise _json_error("not_found", 404)
    accept = request.match_info["action"] == "accept"
    try:
        if accept:
            booking, trip = await confirm_booking(session, int(booking_id), user.id)
        else:
            booking, trip = await reject_booking(session, int(booking_id), user.id)
    except ServiceError as e:
        raise _json_error(e.code, 409)
    if accept:
        await booking_confirmed(bot, session, user, booking, trip)
    else:
        await booking_rejected(bot, session, booking, trip)
    return web.json_response({"status": booking.status, "seats_free": trip.seats_free})


async def cancel_own_trip(request: web.Request) -> web.Response:
    trip = await own_trip(request)
    session = request[SESSION]
    trip, bookings = await cancel_trip(session, trip.id, request[USER].id)
    await trip_cancelled(request.app[BOT], session, trip, bookings)
    return web.json_response({"ok": True, "notified": len(bookings)})


def setup_account_routes(app: web.Application) -> None:
    app.router.add_post("/api/register", register_role)
    app.router.add_post("/api/phone", phone)
    app.router.add_get("/api/account", account)
    app.router.add_put("/api/driver", driver_profile)
    app.router.add_put("/api/name", name)
    app.router.add_post("/api/settings", settings)
    app.router.add_post("/api/trips", create)
    app.router.add_get("/api/driver/trips/{id}", manage_trip)
    app.router.add_post("/api/driver/trips/{id}/cancel", cancel_own_trip)
    app.router.add_post("/api/driver/bookings/{id}/{action:accept|reject}", answer_booking)
