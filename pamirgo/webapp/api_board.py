"""API доски объявлений и фото к ним."""

import re
from datetime import datetime
from pathlib import Path

from aiohttp import web
from sqlalchemy.ext.asyncio import AsyncSession

from ..board import (
    BOARD_PLACES, CATEGORIES, MAX_PHOTOS, PHOTO_MAX_BYTES, can_renew, close_listing, count_by_category,
    create_listing, delete_listing, is_live, listing_photos, my_listings, renew_listing, save_photo,
    search_listings,
)
from ..i18n import t
from ..models import Account, Identity, Listing, User
from ..notify import notify
from ..places import COMPLAINT_REASONS, CURRENCIES
from ..services import ServiceError, add_complaint, is_registered, short_name
from ..timeutil import local_now
from ..ui import ago, fmt_price
from .api import BOT, LANG, SESSION, USER, _json_error
from .api_account import body

PAGE = 20
ADMINS = web.AppKey("admins", frozenset)
MEDIA = web.AppKey("media", Path)
PHOTO_NAME = re.compile(r"^[0-9a-f]{32}\.jpg$")


def price_text(lang: str, x: Listing) -> str:
    if x.price is None:
        return t(lang, "app.bd.negotiable")
    text = fmt_price(lang, x.price, x.currency)
    return text + t(lang, "app.bd.per_month") if x.category == "rent" else text


def card_json(lang: str, x: Listing, photos: list[str], now: datetime) -> dict:
    return {"id": x.id, "cat": x.category, "title": x.title, "place": x.place,
            "price_text": price_text(lang, x), "ago": ago(lang, x.created_at, now),
            "photo": f"/media/{photos[0]}" if photos else None, "photos": len(photos)}


async def cards_json(session: AsyncSession, lang: str, items: list[Listing], now: datetime) -> list[dict]:
    photos = await listing_photos(session, [x.id for x in items])
    return [card_json(lang, x, photos[x.id], now) for x in items]


async def board_boot(session: AsyncSession, lang: str, now: datetime) -> dict:
    """Для главной: сколько объявлений по рубрикам и четыре свежих."""
    return {"categories": CATEGORIES, "places": BOARD_PLACES, "max_photos": MAX_PHOTOS, "currencies": CURRENCIES,
            "counts": await count_by_category(session, now),
            "latest": await cards_json(session, lang, await search_listings(session, now, limit=4), now)}


def status_of(x: Listing, now: datetime) -> str:
    if x.status == "active" and x.expires_at <= now:
        return "expired"
    return x.status


def own_json(lang: str, x: Listing, photos: list[str], now: datetime) -> dict:
    days = max(0, (x.expires_at - now).days)
    return {**card_json(lang, x, photos, now), "status": status_of(x, now), "days_left": days,
            "can_renew": can_renew(x, now)}


async def board(request: web.Request) -> web.Response:
    q = request.query
    cat = q.get("cat") if q.get("cat") in CATEGORIES else None
    place = q.get("place") if q.get("place") in BOARD_PLACES else None
    offset = int(q["offset"]) if q.get("offset", "").isdigit() else 0
    now = local_now()
    found = await search_listings(request[SESSION], now, category=cat, place=place,
                                  query=q.get("q", "")[:60], limit=PAGE + 1, offset=offset)
    return web.json_response({"items": await cards_json(request[SESSION], request[LANG], found[:PAGE], now),
                              "more": len(found) > PAGE})


def listing_id(request: web.Request) -> int:
    raw = request.match_info["id"]
    if not raw.isdigit():
        raise _json_error("not_found", 404)
    return int(raw)


async def detail(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    x = await session.get(Listing, listing_id(request))
    now = local_now()
    own = x is not None and x.user_id == user.id
    if x is None or not (own and x.status in ("active", "closed") or is_live(x, now)):
        raise _json_error("not_found", 404)
    author = await session.get(User, x.user_id)
    if author.is_banned and not own:
        raise _json_error("not_found", 404)
    photos = (await listing_photos(session, [x.id]))[x.id]
    data = own_json(lang, x, photos, now) if own else card_json(lang, x, photos, now)
    # контакты видят только зарегистрированные (номер + имя): так номера не собирают боты
    contact = None
    if own or await is_registered(session, user.id):
        account = await session.get(Account, author.id)
        phone = author.phone if x.show_phone and account and account.phone_verified else None
        contact = {"phone": phone, "username": author.username}
    data.update({
        "text": x.text, "photos": [f"/media/{p}" for p in photos], "own": own,
        "date": x.created_at.strftime("%d.%m.%Y"),
        "author": {"name": short_name(await session.get(Identity, author.id), author),
                   "since": author.created_at.strftime("%m.%Y")},
        "contact": contact,
    })
    return web.json_response(data)


async def create(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    data = await body(request)
    now = local_now()
    try:
        x = await create_listing(session, user, data, now)
    except ServiceError as e:
        raise _json_error(e.code, 403 if e.code == "register_required" else 400)
    photos = (await listing_photos(session, [x.id]))[x.id]
    return web.json_response({"listing": own_json(lang, x, photos, now)})


async def upload_photo(request: web.Request) -> web.Response:
    """Фото присылается как есть (image/jpeg), уже уменьшенное в приложении. Читаем с пределом."""
    if request.content_length and request.content_length > PHOTO_MAX_BYTES:
        raise _json_error("photo_too_big", 400)
    data = bytearray()
    while chunk := await request.content.read(64 * 1024):
        data += chunk
        if len(data) > PHOTO_MAX_BYTES:
            raise _json_error("photo_too_big", 400)
    try:
        photo = await save_photo(request[SESSION], request[USER].id, bytes(data), request.app[MEDIA], local_now())
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return web.json_response({"name": photo.name, "url": f"/media/{photo.name}"})


async def mine(request: web.Request) -> web.Response:
    session, lang = request[SESSION], request[LANG]
    items = await my_listings(session, request[USER].id)
    photos = await listing_photos(session, [x.id for x in items])
    now = local_now()
    return web.json_response({"items": [own_json(lang, x, photos[x.id], now) for x in items]})


async def action(request: web.Request) -> web.Response:
    session, user = request[SESSION], request[USER]
    lid, act = listing_id(request), request.match_info["action"]
    try:
        if act == "close":
            await close_listing(session, lid, user.id)
        elif act == "renew":
            await renew_listing(session, lid, user.id, local_now())
        else:
            raise _json_error("not_found", 404)
    except ServiceError as e:
        raise _json_error(e.code, 404 if e.code == "not_found" else 400)
    return web.json_response({"ok": True})


async def remove(request: web.Request) -> web.Response:
    try:
        await delete_listing(request[SESSION], listing_id(request), request[USER].id)
    except ServiceError:
        raise _json_error("not_found", 404)
    return web.json_response({"ok": True})


async def complain(request: web.Request) -> web.Response:
    from ..handlers.admin import complaint_message  # handlers тянут aiogram-роутеры — импорт по месту
    session, user = request[SESSION], request[USER]
    reason = (await body(request)).get("reason")
    if reason not in COMPLAINT_REASONS:
        raise _json_error("bad_request", 400)
    try:
        c = await add_complaint(session, reporter_id=user.id, object_type="listing",
                                object_id=listing_id(request), reason=reason)
    except ServiceError as e:
        raise _json_error(e.code, 404 if e.code == "not_found" else 409)
    for admin_id in request.app[ADMINS]:
        admin = await session.get(User, admin_id)
        al = (admin and admin.lang) or "ru"
        text, markup = await complaint_message(session, c, al)
        await notify(request.app[BOT], admin_id, text, markup)
    return web.json_response({"ok": True})


async def media(request: web.Request) -> web.StreamResponse:
    name = request.match_info["name"]
    path = request.app[MEDIA] / name
    if not PHOTO_NAME.match(name) or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={"Content-Type": "image/jpeg"})


def setup_board_routes(app: web.Application) -> None:
    app.router.add_get("/api/board", board)
    app.router.add_post("/api/board", create)
    app.router.add_get("/api/board/{id}", detail)
    app.router.add_delete("/api/board/{id}", remove)
    app.router.add_post("/api/board/{id}/complain", complain)
    app.router.add_post("/api/board/{id}/{action}", action)
    app.router.add_post("/api/photos", upload_photo)
    app.router.add_get("/api/my/listings", mine)
    app.router.add_get("/media/{name}", media)
