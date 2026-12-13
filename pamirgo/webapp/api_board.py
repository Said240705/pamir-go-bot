"""API доски объявлений, фото, избранного и панели модератора."""

import re
from html import escape
from datetime import datetime
from pathlib import Path

from aiohttp import web
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..board import (
    BOARD_PLACES, CATEGORIES, DISTRICTS, MAX_PHOTOS, PHOTO_MAX_BYTES, SORTS, SUBCATS, attrs_of, board_stats,
    bump_listing, can_renew, close_listing, count_by_category, create_listing, delete_listing, editable_listing,
    favorite_ids, favorite_listings, features, is_live, is_moderator, listing_photos, moderate, my_listings,
    in_archive, next_bump, note_of, pending_listings, premoderation, record_view, renew_listing, restore_listing,
    save_photo, search_all, search_listings, set_favorite, similar_listings, update_listing, views_today,
)
from ..board_events import listing_moderated, listing_pending, staff_ids
from ..i18n import t
from ..models import Account, Complaint, Identity, Listing, User
from ..notify import notify
from ..places import COMPLAINT_REASONS, CURRENCIES
from ..services import ServiceError, add_complaint, is_registered, resolve_complaint, set_ban, short_name
from ..timeutil import local_now
from ..ui import ago, fmt_price
from .api import BOT, LANG, SESSION, USER, _json_error
from .api_account import body

PAGE = 20
ADMINS = web.AppKey("admins", frozenset)
MEDIA = web.AppKey("media", Path)
PHOTO_NAME = re.compile(r"^[0-9a-f]{32}\.jpg$")


async def is_mod(request: web.Request) -> bool:
    return await is_moderator(request[SESSION], request[USER].id, request.app[ADMINS])


# ---------- сериализация ----------

def price_text(lang: str, x: Listing) -> str:
    if x.price is None:
        return t(lang, "app.bd.negotiable")
    text = fmt_price(lang, x.price, x.currency)
    if x.category == "rent":
        text += t(lang, "app.bd.per_day" if attrs_of(x).get("term") == "daily" else "app.bd.per_month")
    return text


def tags(lang: str, x: Listing) -> list[str]:
    """Короткие признаки для карточки: «2-комн.», «посуточно», «Toyota, 2012», «новое»."""
    a = attrs_of(x)
    out = []
    if a.get("rooms"):
        out.append(t(lang, "app.at.rooms", n=a["rooms"]))
    if a.get("term") == "daily":
        out.append(t(lang, "app.at.daily"))
    if a.get("students"):
        out.append(t(lang, "app.at.students"))
    car = ", ".join(str(v) for v in (a.get("brand"), a.get("year")) if v)
    if car:
        out.append(car)
    if a.get("condition"):
        out.append(t(lang, f"app.cond.{a['condition']}"))
    return out


def where(lang: str, x: Listing) -> str:
    place = t(lang, f"place.{x.place}") if x.place else "—"
    return f"{place}, {t(lang, f'app.dist.{x.district}')}" if x.district else place


def card_json(lang: str, x: Listing, photos: list[str], now: datetime, favs: set[int] = frozenset()) -> dict:
    return {"id": x.id, "cat": x.category, "sub": x.subcat, "title": x.title, "place": x.place,
            "where": where(lang, x), "tags": tags(lang, x),
            "price_text": price_text(lang, x), "ago": ago(lang, x.bumped_at or x.created_at, now),
            "photo": f"/media/{photos[0]}" if photos else None, "photos": len(photos), "fav": x.id in favs}


async def cards_json(session: AsyncSession, lang: str, items: list[Listing], now: datetime,
                     user_id: int | None = None) -> list[dict]:
    ids = [x.id for x in items]
    photos = await listing_photos(session, ids)
    favs = await favorite_ids(session, user_id, ids) if user_id else set()
    return [card_json(lang, x, photos[x.id], now, favs) for x in items]


async def board_boot(session: AsyncSession, lang: str, now: datetime, user_id: int,
                     admin_ids: frozenset[int]) -> dict:
    return {"categories": CATEGORIES, "subcats": SUBCATS, "places": BOARD_PLACES, "districts": DISTRICTS,
            "sorts": SORTS, "max_photos": MAX_PHOTOS, "currencies": CURRENCIES,
            "counts": await count_by_category(session, now),
            "latest": await cards_json(session, lang, await search_listings(session, now, limit=4), now, user_id),
            "features": await features(session),
            "mod": await is_moderator(session, user_id, admin_ids)}


def status_of(x: Listing, now: datetime) -> str:
    if x.status == "active" and x.expires_at <= now:
        return "expired"
    return x.status


def note_json(lang: str, x: Listing) -> dict | None:
    """Причины модератора на языке читателя."""
    note = note_of(x)
    if not note or x.status not in ("fix", "removed"):
        return None
    return {"reasons": [t(lang, f"mr.{code}") for code in note.get("r", [])], "text": note.get("t", "")}


def own_json(lang: str, x: Listing, photos: list[str], now: datetime, today: int = 0) -> dict:
    return {**card_json(lang, x, photos, now), "status": status_of(x, now),
            "days_left": max(0, (x.expires_at - now).days), "can_renew": can_renew(x, now),
            "can_bump": is_live(x, now) and next_bump(x) <= now, "archived": in_archive(x, now),
            "next_bump": next_bump(x).strftime("%d.%m"), "views": x.views or 0, "views_today": today,
            "sold": x.sold, "note": note_json(lang, x), "title": x.title or t(lang, "app.bd.draft")}


def form_json(x: Listing, photos: list[str]) -> dict:
    """Всё, что нужно форме редактирования."""
    return {"category": x.category or None, "subcat": x.subcat, "place": x.place or None, "district": x.district,
            "title": x.title, "text": x.text, "price": "" if x.price is None else str(x.price),
            "currency": x.currency, "show_phone": x.show_phone, "attrs": attrs_of(x),
            "contact_name": x.contact_name or "", "contact_phone": x.contact_phone or "",
            "photos": [{"name": p, "url": f"/media/{p}"} for p in photos], "status": x.status}


# ---------- лента ----------

def _int(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() and len(value) < 10 else None


async def board(request: web.Request) -> web.Response:
    q = request.query
    cat = q.get("cat") if q.get("cat") in CATEGORIES else None
    sub = q.get("sub") if cat and q.get("sub") in SUBCATS[cat] else None
    place = q.get("place") if q.get("place") in BOARD_PLACES else None
    district = q.get("district") if place and q.get("district") in DISTRICTS.get(place, []) else None
    sort = q.get("sort") if q.get("sort") in SORTS else "new"
    offset = _int(q.get("offset")) or 0
    now = local_now()
    found = await search_listings(request[SESSION], now, category=cat, subcat=sub, place=place, district=district,
                                  query=q.get("q", "")[:60], price_min=_int(q.get("min")),
                                  price_max=_int(q.get("max")), with_photo=q.get("photo") == "1", sort=sort,
                                  limit=PAGE + 1, offset=offset)
    return web.json_response({
        "items": await cards_json(request[SESSION], request[LANG], found[:PAGE], now, request[USER].id),
        "more": len(found) > PAGE})


def listing_id(request: web.Request) -> int:
    raw = request.match_info["id"]
    if not raw.isdigit():
        raise _json_error("not_found", 404)
    return int(raw)


async def contact_of(session: AsyncSession, x: Listing, author: User, viewer_id: int, staff: bool) -> dict | None:
    """Контакты видят только зарегистрированные (номер + имя): так номера не собирают боты."""
    if not (staff or await is_registered(session, viewer_id)):
        return None
    if x.contact_phone:  # объявление модератор подал за другого человека
        return {"phone": x.contact_phone, "username": None}
    account = await session.get(Account, author.id)
    phone = author.phone if x.show_phone and account and account.phone_verified else None
    return {"phone": phone, "username": author.username}


async def detail(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    x = await session.get(Listing, listing_id(request))
    now = local_now()
    mod = await is_mod(request)
    own = x is not None and x.user_id == user.id
    visible = x is not None and (is_live(x, now) or (own or mod) and x.status in (
        "active", "closed", "archived", "pending", "draft", "fix") or own and x.status == "removed")
    if not visible:
        raise _json_error("not_found", 404)
    author = await session.get(User, x.user_id)
    if author.is_banned and not (own or mod):
        raise _json_error("not_found", 404)
    await record_view(session, x, user.id)
    photos = (await listing_photos(session, [x.id]))[x.id]
    favs = await favorite_ids(session, user.id, [x.id])
    today = (await views_today(session, [x.id], now)).get(x.id, 0)
    data = own_json(lang, x, photos, now, today) if own or mod else card_json(lang, x, photos, now, favs)
    data["fav"] = x.id in favs
    data.setdefault("views", x.views or 0)
    data.setdefault("views_today", today)
    contact = await contact_of(session, x, author, user.id, own or mod)
    name = x.contact_name or short_name(await session.get(Identity, author.id), author)
    similar = await similar_listings(session, x, now) if is_live(x, now) else []
    data.update({
        "text": x.text, "photos": [f"/media/{p}" for p in photos], "own": own, "can_edit": own or mod,
        "date": x.created_at.strftime("%d.%m.%Y"),
        "author": {"name": name, "since": author.created_at.strftime("%m.%Y"), "by_mod": bool(x.by_mod)},
        "contact": contact,
        "similar": await cards_json(session, lang, similar, now, user.id),
    })
    if own or mod:
        data["form"] = form_json(x, photos)
    if mod:
        data["mod"] = {"author_id": author.id, "author": author.name, "banned": author.is_banned}
    return web.json_response(data)


# ---------- подача и правка ----------

async def create(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    data = await body(request)
    now = local_now()
    mod = await is_mod(request)
    try:
        x = await create_listing(session, user, data, now, mod=mod, premod=await premoderation(session))
    except ServiceError as e:
        raise _json_error(e.code, 403 if e.code == "register_required" else 400)
    if x.status == "pending":
        await listing_pending(request.app[BOT], session, x, request.app[ADMINS])
    photos = (await listing_photos(session, [x.id]))[x.id]
    return web.json_response({"listing": own_json(lang, x, photos, now)})


async def edit(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    data = await body(request)
    now = local_now()
    mod = await is_mod(request)
    try:
        before = (await editable_listing(session, listing_id(request), user.id, mod)).status
        x = await update_listing(session, listing_id(request), user, data, now, mod=mod,
                                 premod=await premoderation(session))
    except ServiceError as e:
        raise _json_error(e.code, 404 if e.code == "not_found" else 400)
    if x.status == "pending" and before != "pending":
        await listing_pending(request.app[BOT], session, x, request.app[ADMINS])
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
        photo = await save_photo(request[SESSION], request[USER].id, bytes(data), request.app[MEDIA], local_now(),
                                 mod=await is_mod(request))
    except ServiceError as e:
        raise _json_error(e.code, 400)
    return web.json_response({"name": photo.name, "url": f"/media/{photo.name}"})


# ---------- мои, избранное, действия ----------

async def mine(request: web.Request) -> web.Response:
    session, lang = request[SESSION], request[LANG]
    items = await my_listings(session, request[USER].id)
    photos = await listing_photos(session, [x.id for x in items])
    now = local_now()
    today = await views_today(session, [x.id for x in items], now)
    return web.json_response({"items": [own_json(lang, x, photos[x.id], now, today.get(x.id, 0)) for x in items]})


async def favorites(request: web.Request) -> web.Response:
    now = local_now()
    items = await favorite_listings(request[SESSION], request[USER].id, now)
    return web.json_response({"items": await cards_json(request[SESSION], request[LANG], items, now, request[USER].id)})


async def action(request: web.Request) -> web.Response:
    session, user, lang = request[SESSION], request[USER], request[LANG]
    lid, act = listing_id(request), request.match_info["action"]
    now = local_now()
    mod = await is_mod(request)
    data = await body(request) if request.can_read_body else {}
    result = {"ok": True}
    try:
        if act == "close":
            await close_listing(session, lid, user.id, mod, data.get("sold"))
        elif act == "restore":
            x = await restore_listing(session, lid, user.id, now, mod=mod, premod=await premoderation(session))
            result["status"] = x.status
            if x.status == "pending":
                await listing_pending(request.app[BOT], session, x, request.app[ADMINS])
        elif act == "renew":
            await renew_listing(session, lid, user.id, now)
        elif act == "bump":
            await bump_listing(session, lid, user.id, now, mod)
        elif act == "fav":
            await set_favorite(session, user.id, lid, bool(data.get("on")), now)
        elif act == "phone":
            # Ссылка tel: внутри Telegram на iPhone не открывается — бот присылает номер в чат, там он
            # кликабельный. Только тому, кто попросил, и только если контакт ему и так виден.
            x = await session.get(Listing, lid)
            if x is None or not is_live(x, now):
                raise ServiceError("not_found")
            contact = await contact_of(session, x, await session.get(User, x.user_id), user.id, mod)
            if not contact or not contact["phone"]:
                raise _json_error("forbidden", 403)
            await notify(request.app[BOT], user.id, t(lang, "bd.phone_msg", title=escape(x.title),
                                                       phone=contact["phone"]))
        elif act in ("approve", "reject", "fix", "hide") and mod:
            x = await moderate(session, lid, act, now, reasons=data.get("reasons"), text=data.get("text"))
            await listing_moderated(request.app[BOT], session, x, act)
        else:
            raise _json_error("not_found", 404)
    except ServiceError as e:
        raise _json_error(e.code, 404 if e.code == "not_found" else 400)
    return web.json_response(result)


async def remove(request: web.Request) -> web.Response:
    try:
        status = await delete_listing(request[SESSION], listing_id(request), request[USER].id, await is_mod(request))
    except ServiceError:
        raise _json_error("not_found", 404)
    return web.json_response({"ok": True, "status": status})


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
    for admin_id in await staff_ids(session, request.app[ADMINS]):
        admin = await session.get(User, admin_id)
        al = (admin and admin.lang) or "ru"
        text, markup = await complaint_message(session, c, al)
        await notify(request.app[BOT], admin_id, text, markup)
    return web.json_response({"ok": True})


# ---------- панель модератора ----------

async def require_mod(request: web.Request) -> None:
    if not await is_mod(request):
        raise _json_error("forbidden", 403)


async def mod_panel(request: web.Request) -> web.Response:
    await require_mod(request)
    session, lang = request[SESSION], request[LANG]
    now = local_now()
    pending = await pending_listings(session)
    complaints = list(await session.scalars(select(Complaint).where(
        Complaint.status == "open", Complaint.object_type == "listing").order_by(Complaint.id)))
    reported = {c.object_id: await session.get(Listing, c.object_id) for c in complaints}
    photos = await listing_photos(session, [x.id for x in pending] + [x.id for x in reported.values() if x])
    items = []
    for c in complaints:
        x = reported.get(c.object_id)
        if x is None:
            continue
        items.append({"id": c.id, "reason": t(lang, f"cm.r.{c.reason}"), "listing": card_json(lang, x, photos[x.id], now),
                      "status": status_of(x, now)})
    return web.json_response({
        "stats": await board_stats(session, now), "premod": await premoderation(session),
        "pending": [card_json(lang, x, photos[x.id], now) for x in pending],
        "complaints": items,
    })


async def mod_search(request: web.Request) -> web.Response:
    await require_mod(request)
    session, lang = request[SESSION], request[LANG]
    now = local_now()
    items = await search_all(session, request.query.get("q", "")[:60])
    photos = await listing_photos(session, [x.id for x in items])
    return web.json_response({"items": [{**card_json(lang, x, photos[x.id], now), "status": status_of(x, now)}
                                        for x in items]})


async def mod_complaint(request: web.Request) -> web.Response:
    await require_mod(request)
    cid, act = request.match_info["id"], request.match_info["action"]
    if not cid.isdigit() or act not in ("ban", "delete", "dismiss"):
        raise _json_error("not_found", 404)
    try:
        await resolve_complaint(request[SESSION], int(cid), act)
    except ServiceError:
        raise _json_error("already", 409)
    return web.json_response({"ok": True})


async def mod_ban(request: web.Request) -> web.Response:
    """Бан автора: все его объявления сразу пропадают из ленты (её фильтр скрывает забаненных)."""
    await require_mod(request)
    session = request[SESSION]
    uid = (await body(request)).get("user_id")
    if not isinstance(uid, int) or uid in request.app[ADMINS] or uid == request[USER].id:
        raise _json_error("bad_request", 400)
    if not await set_ban(session, uid, True):
        raise _json_error("not_found", 404)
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
    app.router.add_put("/api/board/{id}", edit)
    app.router.add_delete("/api/board/{id}", remove)
    app.router.add_post("/api/board/{id}/complain", complain)
    app.router.add_post("/api/board/{id}/{action}", action)
    app.router.add_post("/api/photos", upload_photo)
    app.router.add_get("/api/my/listings", mine)
    app.router.add_get("/api/favorites", favorites)
    app.router.add_get("/api/mod", mod_panel)
    app.router.add_get("/api/mod/listings", mod_search)
    app.router.add_post("/api/mod/complaints/{id}/{action}", mod_complaint)
    app.router.add_post("/api/mod/ban", mod_ban)
    app.router.add_get("/media/{name}", media)
