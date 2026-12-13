"""Доска объявлений: жильё, продам/куплю, работа, услуги. Без Telegram — проверяется тестами.

Объявления подают сами люди, поэтому защита от спама и мусора здесь же: только после регистрации
(номер + имя), не больше MAX_ACTIVE живых объявлений и MAX_PER_DAY новых в сутки, срок жизни 30 дней.
Модераторы подают без лимитов, в том числе за другого человека (с его согласия), правят и снимают любые
объявления и, если включена премодерация, проверяют новые объявления до публикации.
"""

import json
import re
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Account, Favorite, Listing, ListingView, Notice, Photo, Setting, User
from .places import CURRENCIES, PLACES
from .services import ServiceError, is_registered
from .timeutil import local_now

CATEGORIES = ["rent", "rent_need", "sell", "buy", "job", "service"]
CATEGORY_EMOJI = {"rent": "🏠", "rent_need": "🔑", "sell": "🏷", "buy": "🛒", "job": "💼", "service": "🛠"}
_GOODS = ["auto", "phones", "electronics", "home", "clothes", "other"]
SUBCATS = {
    "rent": ["flat", "room", "house"], "rent_need": ["flat", "room", "house"],
    "sell": _GOODS, "buy": _GOODS,
    "job": ["vacancy", "resume"],
    "service": ["transport", "repair", "beauty", "tutor", "other"],
}
BOARD_PLACES = PLACES + ["russia", "other"]
DISTRICTS = {"dushanbe": ["sino", "shohmansur", "firdavsi", "somoni"]}
SORTS = ("new", "cheap", "expensive")
FEATURES = ("rides", "parcels")        # разделы, которые админ включает из бота (/features)
BUMP_EVERY = timedelta(days=7)
DRAFT_LIFETIME = timedelta(days=7)
LIFETIME = timedelta(days=30)
RENEW_BEFORE = timedelta(days=3)       # продлить можно за 3 дня до конца (и после)
EXPIRY_NOTICE = timedelta(days=2)      # напоминаем автору за 2 дня
KEEP_EXPIRED = timedelta(days=60)      # потом объявление и фото удаляются насовсем
MAX_ACTIVE = 10
MAX_PER_DAY = 5
MAX_PHOTOS = 10
TITLE_MIN, TITLE_MAX, TEXT_MAX = 3, 80, 1000
MAX_PRICE = 100_000_000
PHOTO_MAX_BYTES = 1_500_000
PHOTOS_PER_DAY = 40
MOD_PHOTOS_PER_DAY = 500
PHOTO_ORPHAN_AFTER = timedelta(days=1)
MOD_REASONS = ("photo", "text", "price", "category", "contact", "duplicate", "forbidden")
NOTE_MAX = 300
SOLD = ("here", "other")
OWN_STATUSES = ("active", "closed", "archived", "pending", "draft", "fix")
ARCHIVE_STATUSES = ("closed", "archived")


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


async def save_photo(session: AsyncSession, user_id: int, data: bytes, media_dir: Path, now: datetime,
                     *, mod: bool = False) -> Photo:
    if len(data) > PHOTO_MAX_BYTES:
        raise ServiceError("photo_too_big")
    clean = strip_jpeg_metadata(data)
    today = await session.scalar(select(func.count()).select_from(Photo).where(
        Photo.user_id == user_id, Photo.created_at >= now - timedelta(days=1)))
    if today >= (MOD_PHOTOS_PER_DAY if mod else PHOTOS_PER_DAY):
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
        Listing.status.in_(["active", "closed", "archived"]), Listing.expires_at < now - KEEP_EXPIRED))
    for listing in old:
        listing.status = "deleted"
    drafts = await session.scalars(select(Listing).where(
        Listing.status == "draft", Listing.created_at < now - DRAFT_LIFETIME))
    for listing in drafts:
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


# ---------- настройки, модераторы, разделы ----------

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


async def moderator_ids(session: AsyncSession) -> set[int]:
    raw = await get_setting(session, "mods") or ""
    return {int(x) for x in raw.split(",") if x.strip().lstrip("-").isdigit()}


async def is_moderator(session: AsyncSession, user_id: int, admin_ids: frozenset[int]) -> bool:
    return user_id in admin_ids or user_id in await moderator_ids(session)


async def set_moderator(session: AsyncSession, user_id: int, on: bool) -> set[int]:
    ids = await moderator_ids(session)
    ids = ids | {user_id} if on else ids - {user_id}
    await set_setting(session, "mods", ",".join(str(i) for i in sorted(ids)) or None)
    return ids


async def features(session: AsyncSession) -> dict[str, bool]:
    """Режим запуска: пока работает только доска, остальные разделы — «скоро»."""
    return {f: await get_setting(session, f"feature.{f}") == "on" for f in FEATURES}


async def set_feature(session: AsyncSession, name: str, on: bool) -> None:
    if name not in FEATURES:
        raise ServiceError("bad_feature")
    await set_setting(session, f"feature.{name}", "on" if on else "off")


async def premoderation(session: AsyncSession) -> bool:
    return await get_setting(session, "premod") == "on"


# ---------- проверка полей ----------

def _clean(value, limit: int) -> str:
    """Одна строка: лишние пробелы убираем. Обрезаем до limit."""
    return " ".join(str(value or "").split())[:limit]


def _clean_text(value, limit: int) -> str:
    """Описание: переносы строк оставляем, но не больше двух пустых подряд."""
    text = re.sub(r"[ \t]+", " ", str(value or "").replace("\r", "")).strip()
    return re.sub(r"\n{3,}", "\n\n", text)[:limit]


PHONE_RE = re.compile(r"^\+?[0-9]{9,15}$")


def clean_phone(value) -> str | None:
    raw = re.sub(r"[\s()\-]", "", str(value or ""))
    if not raw:
        return None
    if not PHONE_RE.match(raw):
        raise ServiceError("bad_phone")
    if len(raw) == 9 and not raw.startswith("+"):  # местный номер Таджикистана
        raw = "+992" + raw
    return raw if raw.startswith("+") else "+" + raw


def clean_attrs(category: str, subcat: str | None, raw, now: datetime) -> dict:
    """Дополнительные поля рубрики. Лишнее выкидываем, неверное — ошибка."""
    raw = raw if isinstance(raw, dict) else {}
    out: dict = {}
    housing = category in ("rent", "rent_need")
    if housing and subcat in ("flat", "house") and raw.get("rooms") not in (None, ""):
        try:
            rooms = int(raw["rooms"])
        except (TypeError, ValueError):
            raise ServiceError("bad_attrs")
        if not 1 <= rooms <= 10:
            raise ServiceError("bad_attrs")
        out["rooms"] = rooms
    if category == "rent":
        if raw.get("term") in ("long", "daily"):
            out["term"] = raw["term"]
        if raw.get("students"):
            out["students"] = True
    if category in ("sell", "buy") and subcat == "auto":
        brand = _clean(raw.get("brand"), 30)
        if brand:
            out["brand"] = brand
        if raw.get("year") not in (None, ""):
            try:
                year = int(raw["year"])
            except (TypeError, ValueError):
                raise ServiceError("bad_attrs")
            if not 1960 <= year <= now.year + 1:
                raise ServiceError("bad_attrs")
            out["year"] = year
    if category == "sell" and subcat != "auto" and raw.get("condition") in ("new", "used"):
        out["condition"] = raw["condition"]
    return out


def attrs_of(listing: Listing) -> dict:
    try:
        return json.loads(listing.attrs) if listing.attrs else {}
    except ValueError:
        return {}


def _validate(user: User, data: dict, now: datetime, mod: bool) -> dict:
    category, place = data.get("category"), data.get("place")
    if category not in CATEGORIES:
        raise ServiceError("bad_category")
    subcat = data.get("subcat") or None
    if subcat is not None and subcat not in SUBCATS[category]:
        raise ServiceError("bad_category")
    if place not in BOARD_PLACES:
        raise ServiceError("bad_place")
    district = data.get("district") or None
    if district is not None and district not in DISTRICTS.get(place, []):
        raise ServiceError("bad_place")
    title = _clean(data.get("title"), TITLE_MAX + 1)
    if not TITLE_MIN <= len(title) <= TITLE_MAX:
        raise ServiceError("bad_title")
    text = _clean_text(data.get("text"), TEXT_MAX + 1)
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
    contact_name = contact_phone = None
    if mod:  # модератор подаёт за другого человека: его имя и номер
        contact_phone = clean_phone(data.get("contact_phone"))
        contact_name = _clean(data.get("contact_name"), 64) or None
        if contact_name and not contact_phone:
            raise ServiceError("bad_phone")
    if not show_phone and not user.username and not contact_phone:
        raise ServiceError("no_contact")  # иначе с автором никак не связаться
    attrs = clean_attrs(category, subcat, data.get("attrs"), now)
    return dict(category=category, subcat=subcat, place=place, district=district, title=title, text=text,
                search=f"{title}\n{text}".lower(), price=price, currency=currency, show_phone=show_phone,
                contact_name=contact_name, contact_phone=contact_phone,
                attrs=json.dumps(attrs, ensure_ascii=False) if attrs else None)


async def _take_photos(session: AsyncSession, owner_id: int, names, listing: Listing | None) -> list[Photo]:
    """Фото должны быть загружены этим же человеком и не прикреплены к другому объявлению."""
    if not isinstance(names, list) or len(names) > MAX_PHOTOS:
        raise ServiceError("bad_photo")
    photos: list[Photo] = []
    for name in names:
        photo = await session.get(Photo, str(name))
        if (photo is None or photo in photos or
                (photo.listing_id is None and photo.user_id != owner_id) or
                (photo.listing_id is not None and (listing is None or photo.listing_id != listing.id))):
            raise ServiceError("bad_photo")
        photos.append(photo)
    return photos


async def _attach(session: AsyncSession, listing: Listing, photos: list[Photo]) -> None:
    keep = {p.name for p in photos}
    for old in await session.scalars(select(Photo).where(Photo.listing_id == listing.id)):
        if old.name not in keep:
            old.listing_id = None  # отвязанное фото удалит фоновая уборка
    for pos, photo in enumerate(photos):
        photo.listing_id, photo.position = listing.id, pos


# ---------- объявления ----------

async def create_listing(session: AsyncSession, user: User, data: dict, now: datetime, *,
                         mod: bool = False, premod: bool = False) -> Listing:
    if not await is_registered(session, user.id):
        raise ServiceError("register_required")
    fields = _validate(user, data, now, mod)
    photos = await _take_photos(session, user.id, data.get("photos") or [], None)
    if not mod:
        active = await session.scalar(select(func.count()).select_from(Listing).where(
            Listing.user_id == user.id, Listing.status.in_(["active", "pending"]), Listing.expires_at > now))
        if active >= MAX_ACTIVE:
            raise ServiceError("too_many_listings")
        recent = await session.scalar(select(func.count()).select_from(Listing).where(
            Listing.user_id == user.id, Listing.created_at >= now - timedelta(days=1)))
        if recent >= MAX_PER_DAY:
            raise ServiceError("daily_limit")
    listing = Listing(user_id=user.id, **fields, by_mod=mod or None, views=0, contacts=0,
                      status="pending" if premod and not mod else "active",
                      created_at=now, expires_at=now + LIFETIME)
    session.add(listing)
    await session.flush()
    await _attach(session, listing, photos)
    return listing


async def create_draft(session: AsyncSession, user_id: int, text: str, photo_names: list[str], now: datetime,
                       *, phone: str | None = None, price: int | None = None) -> Listing:
    """Черновик из поста, пересланного модератором боту: рубрику и место он выберет в приложении."""
    text = _clean_text(text, TEXT_MAX)
    first = next((line for line in text.split("\n") if line.strip()), "")
    title = _clean(first, TITLE_MAX)
    listing = Listing(user_id=user_id, category="", place="", title=title, text=text, search=text.lower(),
                      price=price, show_phone=True, contact_phone=phone, by_mod=True, views=0, contacts=0,
                      status="draft", created_at=now, expires_at=now + LIFETIME)
    session.add(listing)
    await session.flush()
    photos = [await session.get(Photo, n) for n in photo_names[:MAX_PHOTOS]]
    await _attach(session, listing, [p for p in photos if p is not None])
    return listing


async def add_draft_photo(session: AsyncSession, listing: Listing, photo: Photo) -> bool:
    count = await session.scalar(select(func.count()).select_from(Photo).where(Photo.listing_id == listing.id))
    if count >= MAX_PHOTOS:
        return False
    photo.listing_id, photo.position = listing.id, count
    return True


async def editable_listing(session: AsyncSession, listing_id: int, user_id: int, mod: bool) -> Listing:
    listing = await session.get(Listing, listing_id)
    if (listing is None or listing.status not in ("active", "pending", "draft", "fix") or
            (listing.user_id != user_id and not mod)):
        raise ServiceError("not_found")
    return listing


async def update_listing(session: AsyncSession, listing_id: int, user: User, data: dict, now: datetime, *,
                         mod: bool = False, premod: bool = False) -> Listing:
    listing = await editable_listing(session, listing_id, user.id, mod)
    owner = await session.get(User, listing.user_id)
    fields = _validate(owner, data, now, mod)
    if not mod or listing.user_id != user.id and not listing.by_mod:
        # модератор правит чужое объявление — контакты автора не трогаем
        fields.update(contact_name=listing.contact_name, contact_phone=listing.contact_phone)
    photos = await _take_photos(session, listing.user_id, data.get("photos") or [], listing)
    for k, v in fields.items():
        setattr(listing, k, v)
    listing.updated_at = now
    await _attach(session, listing, photos)
    if listing.status == "draft":  # публикация черновика
        listing.status, listing.created_at, listing.expires_at = "active", now, now + LIFETIME
    elif listing.status == "fix" and not mod:
        listing.status = "pending"  # автор исправил — снова к модератору
    elif listing.status == "fix" and mod:
        listing.status, listing.mod_note = "active", None
    elif premod and not mod and listing.status == "active":
        listing.status = "pending"  # правку без проверки не пропускаем
    return listing


def is_live(listing: Listing, now: datetime) -> bool:
    return listing.status == "active" and listing.expires_at > now


def _live(now: datetime):
    banned = select(User.id).where(User.is_banned.is_(True))
    return (Listing.status == "active", Listing.expires_at > now, Listing.user_id.not_in(banned))


def _fresh():
    return func.coalesce(Listing.bumped_at, Listing.created_at)


async def search_listings(session: AsyncSession, now: datetime, *, category: str | None = None,
                          subcat: str | None = None, place: str | None = None, district: str | None = None,
                          query: str | None = None, price_min: int | None = None, price_max: int | None = None,
                          with_photo: bool = False, sort: str = "new", exclude: int | None = None,
                          limit: int = 20, offset: int = 0) -> list[Listing]:
    stmt = select(Listing).where(*_live(now))
    if category:
        stmt = stmt.where(Listing.category == category)
    if subcat:
        stmt = stmt.where(Listing.subcat == subcat)
    if place:
        stmt = stmt.where(Listing.place == place)
    if district:
        stmt = stmt.where(Listing.district == district)
    for word in (query or "").lower().split()[:5]:
        pattern = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Listing.search.like(f"%{pattern}%", escape="\\"))
    if price_min is not None:
        stmt = stmt.where(Listing.price >= price_min)
    if price_max is not None:
        stmt = stmt.where(Listing.price <= price_max)
    if with_photo:
        stmt = stmt.where(Listing.id.in_(select(Photo.listing_id).where(Photo.listing_id.is_not(None))))
    if exclude:
        stmt = stmt.where(Listing.id != exclude)
    if sort == "cheap":
        order = (Listing.price.is_(None), Listing.price.asc(), _fresh().desc())
    elif sort == "expensive":
        order = (Listing.price.is_(None), Listing.price.desc(), _fresh().desc())
    else:
        order = (_fresh().desc(), Listing.id.desc())
    stmt = stmt.order_by(*order).limit(limit).offset(offset)
    return list(await session.scalars(stmt))


async def similar_listings(session: AsyncSession, listing: Listing, now: datetime, limit: int = 6) -> list[Listing]:
    stmt = (select(Listing).where(*_live(now), Listing.category == listing.category, Listing.id != listing.id)
            .order_by((Listing.subcat == listing.subcat).desc(), (Listing.place == listing.place).desc(),
                      _fresh().desc())
            .limit(limit))
    return list(await session.scalars(stmt))


async def count_by_category(session: AsyncSession, now: datetime) -> dict[str, int]:
    rows = await session.execute(select(Listing.category, func.count()).where(*_live(now))
                                 .group_by(Listing.category))
    counts = {c: 0 for c in CATEGORIES}
    counts.update({c: n for c, n in rows if c in counts})
    return counts


async def new_listings(session: AsyncSession, since: datetime, now: datetime, limit: int = 10) -> list[Listing]:
    return list(await session.scalars(select(Listing).where(*_live(now), Listing.created_at >= since)
                                      .order_by(Listing.created_at.desc()).limit(limit)))


async def count_new_listings(session: AsyncSession, since: datetime, now: datetime) -> int:
    return await session.scalar(select(func.count()).select_from(Listing)
                                .where(*_live(now), Listing.created_at >= since))


async def my_listings(session: AsyncSession, user_id: int) -> list[Listing]:
    return list(await session.scalars(select(Listing).where(
        Listing.user_id == user_id, Listing.status.in_([*OWN_STATUSES, "removed"]))
        .order_by(Listing.created_at.desc()).limit(100)))


async def own_listing(session: AsyncSession, listing_id: int, user_id: int, mod: bool = False) -> Listing:
    listing = await session.get(Listing, listing_id)
    if (listing is None or listing.status not in OWN_STATUSES or
            (listing.user_id != user_id and not mod)):
        raise ServiceError("not_found")
    return listing


async def close_listing(session: AsyncSession, listing_id: int, user_id: int, mod: bool = False,
                        sold: str | None = None) -> Listing:
    """«Снять с публикации» — объявление уходит в архив, его можно вернуть."""
    listing = await own_listing(session, listing_id, user_id, mod)
    if listing.status not in ("active", "pending", "fix"):
        raise ServiceError("already")
    listing.status, listing.sold = "closed", sold if sold in SOLD else None
    return listing


async def delete_listing(session: AsyncSession, listing_id: int, user_id: int, mod: bool = False) -> str:
    """Первое удаление — в архив (можно передумать), удаление из архива — насовсем."""
    listing = await own_listing(session, listing_id, user_id, mod)
    listing.status = "deleted" if listing.status in ARCHIVE_STATUSES or listing.status == "draft" else "archived"
    return listing.status


def in_archive(listing: Listing, now: datetime) -> bool:
    return listing.status in ARCHIVE_STATUSES or listing.status == "active" and listing.expires_at <= now


async def restore_listing(session: AsyncSession, listing_id: int, user_id: int, now: datetime, *,
                          mod: bool = False, premod: bool = False) -> Listing:
    """Вернуть из архива: снова на 30 дней. Место в ленте не меняется — «Поднять» отдельно, раз в неделю."""
    listing = await own_listing(session, listing_id, user_id, mod)
    if not in_archive(listing, now):
        raise ServiceError("already")
    if not mod:
        active = await session.scalar(select(func.count()).select_from(Listing).where(
            Listing.user_id == listing.user_id, Listing.status.in_(["active", "pending", "fix"]),
            Listing.expires_at > now))
        if active >= MAX_ACTIVE:
            raise ServiceError("too_many_listings")
    listing.status = "pending" if premod and not mod else "active"
    listing.expires_at, listing.sold = now + LIFETIME, None
    await session.execute(delete(Notice).where(Notice.kind == "lst_exp", Notice.ref_id == listing.id))
    return listing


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


def next_bump(listing: Listing) -> datetime:
    return (listing.bumped_at or listing.created_at) + BUMP_EVERY


async def bump_listing(session: AsyncSession, listing_id: int, user_id: int, now: datetime,
                       mod: bool = False) -> Listing:
    """«Поднять» — бесплатно раз в неделю: объявление снова наверху ленты."""
    listing = await own_listing(session, listing_id, user_id, mod)
    if not is_live(listing, now):
        raise ServiceError("not_found")
    if not mod and next_bump(listing) > now:
        raise ServiceError("too_early_bump")
    listing.bumped_at = now
    return listing


async def due_expiry_notices(session: AsyncSession, now: datetime) -> list[Listing]:
    sent = select(Notice.ref_id).where(Notice.kind == "lst_exp")
    return list(await session.scalars(select(Listing).where(
        *_live(now), Listing.expires_at <= now + EXPIRY_NOTICE, Listing.id.not_in(sent))))


# ---------- просмотры, контакты, избранное ----------

async def record_view(session: AsyncSession, listing: Listing, user_id: int) -> None:
    if listing.user_id == user_id or await session.get(ListingView, (listing.id, user_id)) is not None:
        return
    session.add(ListingView(listing_id=listing.id, user_id=user_id, created_at=local_now()))
    listing.views = (listing.views or 0) + 1


async def views_today(session: AsyncSession, listing_ids: list[int], now: datetime) -> dict[int, int]:
    """Сколько новых людей посмотрели сегодня (с полуночи по Душанбе)."""
    if not listing_ids:
        return {}
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = await session.execute(select(ListingView.listing_id, func.count()).where(
        ListingView.listing_id.in_(listing_ids), ListingView.created_at >= start).group_by(ListingView.listing_id))
    return dict(rows.all())


async def set_favorite(session: AsyncSession, user_id: int, listing_id: int, on: bool, now: datetime) -> None:
    fav = await session.get(Favorite, (user_id, listing_id))
    if on and fav is None:
        listing = await session.get(Listing, listing_id)
        if listing is None or not is_live(listing, now):
            raise ServiceError("not_found")
        session.add(Favorite(user_id=user_id, listing_id=listing_id, created_at=now))
    elif not on and fav is not None:
        await session.delete(fav)


async def favorite_ids(session: AsyncSession, user_id: int, listing_ids: list[int]) -> set[int]:
    if not listing_ids:
        return set()
    return set(await session.scalars(select(Favorite.listing_id).where(
        Favorite.user_id == user_id, Favorite.listing_id.in_(listing_ids))))


async def favorite_listings(session: AsyncSession, user_id: int, now: datetime) -> list[Listing]:
    return list(await session.scalars(
        select(Listing).join(Favorite, Favorite.listing_id == Listing.id)
        .where(Favorite.user_id == user_id, *_live(now)).order_by(Favorite.created_at.desc()).limit(100)))


# ---------- модерация ----------

async def pending_listings(session: AsyncSession) -> list[Listing]:
    return list(await session.scalars(select(Listing).where(Listing.status == "pending")
                                      .order_by(Listing.created_at)))


def clean_note(reasons, text) -> str | None:
    """Причины проверки: коды из списка и/или свой текст модератора. Храним коды — автор прочтёт на своём языке."""
    codes = [r for r in (reasons if isinstance(reasons, list) else []) if r in MOD_REASONS]
    codes = list(dict.fromkeys(codes))
    text = _clean_text(text, NOTE_MAX)
    if not codes and not text:
        return None
    return json.dumps({"r": codes, "t": text}, ensure_ascii=False)


def note_of(listing: Listing) -> dict | None:
    try:
        return json.loads(listing.mod_note) if listing.mod_note else None
    except ValueError:
        return None


async def moderate(session: AsyncSession, listing_id: int, action: str, now: datetime, *,
                   reasons=None, text: str | None = None) -> Listing:
    """approve — опубликовать; fix — вернуть автору на доработку (с причиной);
    reject — отклонить (с причиной); hide — снять живое объявление (причина по желанию)."""
    listing = await session.get(Listing, listing_id)
    if listing is None:
        raise ServiceError("not_found")
    note = clean_note(reasons, text)
    if action == "approve":
        if listing.status not in ("pending", "fix"):
            raise ServiceError("already")
        listing.status, listing.mod_note = "active", None
        if listing.expires_at - now < LIFETIME - timedelta(days=1):
            listing.expires_at = now + LIFETIME
    elif action in ("fix", "reject"):
        if listing.status not in ("pending", "fix", "active"):
            raise ServiceError("already")
        if note is None:
            raise ServiceError("no_reason")
        listing.status, listing.mod_note = ("fix" if action == "fix" else "removed"), note
    elif action == "hide":
        if listing.status not in ("active", "closed", "archived", "pending", "fix"):
            raise ServiceError("already")
        listing.status, listing.mod_note = "removed", note
    else:
        raise ServiceError("bad_request")
    listing.updated_at = now
    return listing


async def board_stats(session: AsyncSession, now: datetime) -> dict[str, int]:
    live = _live(now)
    day = now - timedelta(days=1)

    async def count(*where) -> int:
        return await session.scalar(select(func.count()).select_from(Listing).where(*where)) or 0

    return {
        "live": await count(*live),
        "new_day": await count(*live, Listing.created_at >= day),
        "pending": await count(Listing.status == "pending"),
        "fix": await count(Listing.status == "fix"),
        "by_mod": await count(*live, Listing.by_mod.is_(True)),
        "views": await session.scalar(select(func.coalesce(func.sum(Listing.views), 0)).where(*live)) or 0,
        "views_today": await session.scalar(select(func.count()).select_from(ListingView).where(
            ListingView.created_at >= now.replace(hour=0, minute=0, second=0, microsecond=0))) or 0,
        "users": await session.scalar(select(func.count()).select_from(Account)
                                      .where(Account.phone_verified.is_(True))) or 0,
        "favorites": await session.scalar(select(func.count()).select_from(Favorite)) or 0,
    }


async def search_all(session: AsyncSession, query: str, limit: int = 50) -> list[Listing]:
    """Для модератора: все объявления, кроме удалённых, с поиском."""
    stmt = select(Listing).where(Listing.status.in_(["active", "closed", "archived", "pending", "fix"]))
    for word in (query or "").lower().split()[:5]:
        pattern = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(Listing.search.like(f"%{pattern}%", escape="\\"))
    return list(await session.scalars(stmt.order_by(Listing.created_at.desc()).limit(limit)))


def find_phone(text: str) -> str | None:
    """Номер из текста поста: +992 93 123 45 67, 93-123-45-67, 8 916 …"""
    for m in re.finditer(r"(?:\+?\d[\d\s\-()]{7,17}\d)", text or ""):
        digits = re.sub(r"\D", "", m.group())
        if len(digits) == 9:
            return "+992" + digits
        if 11 <= len(digits) <= 13 and digits.startswith(("992", "7")):
            return "+" + digits
        if len(digits) == 11 and digits.startswith("8"):
            return "+7" + digits[1:]
    return None


def find_price(text: str) -> int | None:
    m = re.search(r"(\d[\d\s]{0,9}\d|\d)\s*(?:сомони|сомон|смн|сом|tjs|с\.)", (text or "").lower())
    if not m:
        return None
    value = int(re.sub(r"\D", "", m.group(1)))
    return value if 0 < value <= MAX_PRICE else None
