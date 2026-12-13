"""Доска объявлений: жильё, продам/куплю, работа, услуги. Без Telegram — проверяется тестами.

Объявления подают сами люди, поэтому защита от спама и мусора здесь же: только после регистрации
(номер + имя), не больше MAX_ACTIVE живых объявлений и MAX_PER_DAY новых в сутки, срок жизни 30 дней.
"""

import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Listing, Notice, Photo, Setting, User
from .places import CURRENCIES, PLACES
from .services import ServiceError, is_registered

CATEGORIES = ["rent", "rent_need", "sell", "buy", "job", "service"]
CATEGORY_EMOJI = {"rent": "🏠", "rent_need": "🔑", "sell": "🏷", "buy": "🛒", "job": "💼", "service": "🛠"}
BOARD_PLACES = PLACES + ["russia", "other"]
LIFETIME = timedelta(days=30)
RENEW_BEFORE = timedelta(days=3)       # продлить можно за 3 дня до конца (и после)
EXPIRY_NOTICE = timedelta(days=2)      # напоминаем автору за 2 дня
KEEP_EXPIRED = timedelta(days=60)      # потом объявление и фото удаляются насовсем
MAX_ACTIVE = 10
MAX_PER_DAY = 5
MAX_PHOTOS = 3
TITLE_MIN, TITLE_MAX, TEXT_MAX = 3, 80, 1000
MAX_PRICE = 100_000_000
PHOTO_MAX_BYTES = 1_500_000
PHOTOS_PER_DAY = 30
PHOTO_ORPHAN_AFTER = timedelta(days=1)


# ---------- фото ----------

def strip_jpeg_metadata(data: bytes) -> bytes:
    """Проверяем, что это JPEG, и вырезаем EXIF (там бывает геометка дома), XMP, IPTC и комментарии."""
    if len(data) < 4 or data[:3] != b"\xff\xd8\xff":
        raise ServiceError("bad_photo")
    out = bytearray(b"\xff\xd8")
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            raise ServiceError("bad_photo")
        marker = data[i + 1] if i + 1 < len(data) else None
        if marker is None:
            raise ServiceError("bad_photo")
        if marker == 0xFF:  # заполнитель
            i += 1
            continue
        if marker in (0x01, *range(0xD0, 0xD8)):  # маркеры без длины
            out += data[i:i + 2]
            i += 2
            continue
        if marker == 0xD9:
            out += data[i:i + 2]
            return bytes(out)
        if i + 4 > len(data):
            raise ServiceError("bad_photo")
        length = int.from_bytes(data[i + 2:i + 4], "big")
        if length < 2 or i + 2 + length > len(data):
            raise ServiceError("bad_photo")
        if marker == 0xDA:  # начало самой картинки — дальше метаданных нет
            out += data[i:]
            return bytes(out)
        if marker not in (0xE1, 0xED, 0xFE):  # APP1 (EXIF/XMP), APP13 (IPTC), COM — выкидываем
            out += data[i:i + 2 + length]
        i += 2 + length
    raise ServiceError("bad_photo")


async def save_photo(session: AsyncSession, user_id: int, data: bytes, media_dir: Path, now: datetime) -> Photo:
    if len(data) > PHOTO_MAX_BYTES:
        raise ServiceError("photo_too_big")
    clean = strip_jpeg_metadata(data)
    today = await session.scalar(select(func.count()).select_from(Photo).where(
        Photo.user_id == user_id, Photo.created_at >= now - timedelta(days=1)))
    if today >= PHOTOS_PER_DAY:
        raise ServiceError("photo_limit")
    name = f"{secrets.token_hex(16)}.jpg"
    media_dir.mkdir(parents=True, exist_ok=True)
    (media_dir / name).write_bytes(clean)
    photo = Photo(name=name, user_id=user_id, created_at=now)
    session.add(photo)
    await session.flush()
    return photo


async def listing_photos(session: AsyncSession, listing_ids: list[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {i: [] for i in listing_ids}
    if not listing_ids:
        return out
    rows = await session.scalars(select(Photo).where(Photo.listing_id.in_(listing_ids))
                                 .order_by(Photo.listing_id, Photo.position))
    for p in rows:
        out[p.listing_id].append(p.name)
    return out


async def cleanup_media(session: AsyncSession, media_dir: Path, now: datetime) -> int:
    """Удаляет файлы: брошенные при подаче, удалённые объявления и давно истёкшие."""
    old = await session.scalars(select(Listing).where(
        Listing.status.in_(["active", "closed"]), Listing.expires_at < now - KEEP_EXPIRED))
    for listing in old:
        listing.status = "deleted"
    gone = select(Listing.id).where(Listing.status.in_(["deleted", "removed"]))
    photos = list(await session.scalars(select(Photo).where(
        (Photo.listing_id.in_(gone)) |
        (Photo.listing_id.is_(None) & (Photo.created_at < now - PHOTO_ORPHAN_AFTER)))))
    for p in photos:
        (media_dir / p.name).unlink(missing_ok=True)
        await session.delete(p)
    await session.flush()
    return len(photos)


# ---------- объявления ----------

def _clean(value, limit: int) -> str:
    text = " ".join(str(value or "").split()) if limit <= TITLE_MAX else str(value or "").strip()
    return text[:limit]


async def create_listing(session: AsyncSession, user: User, data: dict, now: datetime) -> Listing:
    if not await is_registered(session, user.id):
        raise ServiceError("register_required")
    category, place = data.get("category"), data.get("place")
    if category not in CATEGORIES:
        raise ServiceError("bad_category")
    if place not in BOARD_PLACES:
        raise ServiceError("bad_place")
    title = _clean(data.get("title"), TITLE_MAX)
    if len(title) < TITLE_MIN:
        raise ServiceError("bad_title")
    text = _clean(data.get("text"), TEXT_MAX + 1)
    if len(text) > TEXT_MAX:
        raise ServiceError("bad_text")
    price = data.get("price")
    if price in (None, ""):
        price = None
    else:
        try:
            price = int(price)
        except (TypeError, ValueError):
            raise ServiceError("bad_price")
        if not 0 < price <= MAX_PRICE:
            raise ServiceError("bad_price")
    currency = data.get("currency") if data.get("currency") in CURRENCIES else user.currency
    show_phone = bool(data.get("show_phone", True))
    if not show_phone and not user.username:
        raise ServiceError("no_contact")  # иначе с автором никак не связаться
    names = data.get("photos") or []
    if not isinstance(names, list) or len(names) > MAX_PHOTOS:
        raise ServiceError("bad_photo")

    active = await session.scalar(select(func.count()).select_from(Listing).where(
        Listing.user_id == user.id, Listing.status == "active", Listing.expires_at > now))
    if active >= MAX_ACTIVE:
        raise ServiceError("too_many_listings")
    recent = await session.scalar(select(func.count()).select_from(Listing).where(
        Listing.user_id == user.id, Listing.created_at >= now - timedelta(days=1)))
    if recent >= MAX_PER_DAY:
        raise ServiceError("daily_limit")

    photos = []
    for name in names:
        photo = await session.get(Photo, str(name))
        if photo is None or photo.user_id != user.id or photo.listing_id is not None or photo in photos:
            raise ServiceError("bad_photo")
        photos.append(photo)

    listing = Listing(user_id=user.id, category=category, place=place, title=title, text=text,
                      search=f"{title}\n{text}".lower(), price=price, currency=currency,
                      show_phone=show_phone, created_at=now, expires_at=now + LIFETIME)
    session.add(listing)
    await session.flush()
    for pos, photo in enumerate(photos):
        photo.listing_id, photo.position = listing.id, pos
    return listing


def is_live(listing: Listing, now: datetime) -> bool:
    return listing.status == "active" and listing.expires_at > now


def _live(now: datetime):
    banned = select(User.id).where(User.is_banned.is_(True))
    return (Listing.status == "active", Listing.expires_at > now, Listing.user_id.not_in(banned))


async def search_listings(session: AsyncSession, now: datetime, *, category: str | None = None,
                          place: str | None = None, query: str | None = None,
                          limit: int = 20, offset: int = 0) -> list[Listing]:
    stmt = select(Listing).where(*_live(now))
    if category:
        stmt = stmt.where(Listing.category == category)
    if place:
        stmt = stmt.where(Listing.place == place)
    for word in (query or "").lower().split()[:5]:
        pattern = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Listing.search.like(f"%{pattern}%", escape="\\"))
    stmt = stmt.order_by(Listing.created_at.desc(), Listing.id.desc()).limit(limit).offset(offset)
    return list(await session.scalars(stmt))


async def count_by_category(session: AsyncSession, now: datetime) -> dict[str, int]:
    rows = await session.execute(select(Listing.category, func.count()).where(*_live(now))
                                 .group_by(Listing.category))
    counts = {c: 0 for c in CATEGORIES}
    counts.update({c: n for c, n in rows})
    return counts


async def new_listings(session: AsyncSession, since: datetime, now: datetime, limit: int = 10) -> list[Listing]:
    return list(await session.scalars(select(Listing).where(*_live(now), Listing.created_at >= since)
                                      .order_by(Listing.created_at.desc()).limit(limit)))


async def count_new_listings(session: AsyncSession, since: datetime, now: datetime) -> int:
    return await session.scalar(select(func.count()).select_from(Listing)
                                .where(*_live(now), Listing.created_at >= since))


async def my_listings(session: AsyncSession, user_id: int) -> list[Listing]:
    return list(await session.scalars(select(Listing).where(
        Listing.user_id == user_id, Listing.status.in_(["active", "closed"]))
        .order_by(Listing.created_at.desc()).limit(50)))


async def own_listing(session: AsyncSession, listing_id: int, user_id: int) -> Listing:
    listing = await session.get(Listing, listing_id)
    if listing is None or listing.user_id != user_id or listing.status not in ("active", "closed"):
        raise ServiceError("not_found")
    return listing


async def close_listing(session: AsyncSession, listing_id: int, user_id: int) -> Listing:
    listing = await own_listing(session, listing_id, user_id)
    listing.status = "closed"
    return listing


async def delete_listing(session: AsyncSession, listing_id: int, user_id: int) -> None:
    listing = await own_listing(session, listing_id, user_id)
    listing.status = "deleted"


def can_renew(listing: Listing, now: datetime) -> bool:
    return listing.status == "active" and listing.expires_at - now <= RENEW_BEFORE


async def renew_listing(session: AsyncSession, listing_id: int, user_id: int, now: datetime) -> Listing:
    listing = await own_listing(session, listing_id, user_id)
    if not can_renew(listing, now):
        raise ServiceError("too_early_renew")
    listing.expires_at = now + LIFETIME
    # следующее напоминание об окончании — снова один раз
    await session.execute(delete(Notice).where(Notice.kind == "lst_exp", Notice.ref_id == listing.id))
    return listing


async def due_expiry_notices(session: AsyncSession, now: datetime) -> list[Listing]:
    sent = select(Notice.ref_id).where(Notice.kind == "lst_exp")
    return list(await session.scalars(select(Listing).where(
        *_live(now), Listing.expires_at <= now + EXPIRY_NOTICE, Listing.id.not_in(sent))))


# ---------- настройки ----------

async def get_setting(session: AsyncSession, key: str) -> str | None:
    s = await session.get(Setting, key)
    return s.value if s else None


async def set_setting(session: AsyncSession, key: str, value: str | None) -> None:
    s = await session.get(Setting, key)
    if value is None:
        if s:
            await session.delete(s)
    elif s:
        s.value = value
    else:
        session.add(Setting(key=key, value=value))
