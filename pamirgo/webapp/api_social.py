"""API отзывов после поездки и подписок на маршрут."""

from datetime import date

from aiohttp import web

from ..community import active_alerts, add_alert, add_review, delete_alert, pending_reviews
from ..models import Identity, User
from ..places import PLACES
from ..services import ServiceError, full_name
from ..timeutil import local_now
from ..ui import day_label, fmt_time
from .api import LANG, SESSION, USER, _json_error
from .api_account import body


async def reviews(request: web.Request) -> web.Response:
    """Что можно оценить: поездки за последние две недели с подтверждённой бронью."""
    session, user, lang = request[SESSION], request[USER], request[LANG]
    now = local_now()
    items = []
    for booking, trip, target_id, role in await pending_reviews(session, user.id, now):
        target = await session.get(User, target_id)
        items.append({"booking_id": booking.id, "role": role,
                      "name": full_name(await session.get(Identity, target_id), target),
                      "from": trip.from_place, "to": trip.to_place,
                      "day": day_label(lang, trip.depart_at, now.date()), "time": fmt_time(trip.depart_at)})
    return web.json_response({"items": items})


async def post_review(request: web.Request) -> web.Response:
    data = await body(request)
    stars = data.get("stars")
    try:
        await add_review(request[SESSION], request[USER].id, int(data.get("booking_id", 0)),
                         stars=int(stars) if isinstance(stars, (int, str)) and str(stars).isdigit() else None,
                         no_show=bool(data.get("no_show")), text=str(data.get("text") or ""), now=local_now())
    except ServiceError as e:
        raise _json_error(e.code, 404 if e.code == "not_found" else 400)
    except (TypeError, ValueError):
        raise _json_error("not_found", 404)
    return web.json_response({"ok": True})


def alert_json(lang: str, a, today: date) -> dict:
    return {"id": a.id, "from": a.from_place, "to": a.to_place, "date": a.day.isoformat(),
            "day": day_label(lang, a.day, today)}


async def alerts(request: web.Request) -> web.Response:
    today = local_now().date()
    items = await active_alerts(request[SESSION], request[USER].id, today)
    return web.json_response({"items": [alert_json(request[LANG], a, today) for a in items]})


async def post_alert(request: web.Request) -> web.Response:
    data = await body(request)
    frm, to = data.get("from"), data.get("to")
    if frm not in PLACES or to not in PLACES:
        raise _json_error("same_place", 400)
    try:
        day = date.fromisoformat(str(data.get("date")))
    except ValueError:
        raise _json_error("bad_date", 400)
    today = local_now().date()
    try:
        alert = await add_alert(request[SESSION], request[USER].id, frm, to, day, today)
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return web.json_response({"alert": alert_json(request[LANG], alert, today)})


async def remove_alert(request: web.Request) -> web.Response:
    alert_id = request.match_info["id"]
    try:
        await delete_alert(request[SESSION], request[USER].id, int(alert_id) if alert_id.isdigit() else 0)
    except ServiceError:
        raise _json_error("not_found", 404)
    return web.json_response({"ok": True})


def setup_social_routes(app: web.Application) -> None:
    app.router.add_get("/api/reviews", reviews)
    app.router.add_post("/api/reviews", post_review)
    app.router.add_get("/api/alerts", alerts)
    app.router.add_post("/api/alerts", post_alert)
    app.router.add_delete("/api/alerts/{id}", remove_alert)
