"""Бизнес-логика без Telegram: её проверяют тесты.

Функции не делают commit: транзакцией управляет middleware (или тест).
Ошибки возвращаются строковыми кодами, которые переводятся в i18n.
"""

import re
from datetime import date, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from .models import (
    Account, Booking, Complaint, DriverProfile, Identity, Listing, Parcel, ParcelOffer, RoadReport, Trip, User,
)
from .timeutil import local_now

REPORT_COOLDOWN = timedelta(minutes=30)
REPORT_STALE_AFTER = timedelta(hours=24)
MAX_SEATS = 8
MAX_PRICE = 1_000_000
MAX_DAYS_AHEAD = 60
FIRST_LICENSE_YEAR = 1960


class ServiceError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# ---------- пользователи ----------

async def get_or_create_user(
    session: AsyncSession, user_id: int, name: str, username: str | None
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        user = User(id=user_id, name=name[:128], username=username)
        session.add(user)
        await session.flush()
    else:
        user.name = name[:128]
        user.username = username
    return user


async def set_ban(session: AsyncSession, user_id: int, banned: bool) -> bool:
    user = await session.get(User, user_id)
    if user is None:
        return False
    user.is_banned = banned
    if banned:
        await session.execute(
            update(Trip).where(Trip.driver_id == user_id, Trip.status == "active")
            .values(status="deleted")
        )
        await session.execute(
            update(Parcel).where(Parcel.sender_id == user_id, Parcel.status == "open")
            .values(status="closed")
        )
    return True


# ---------- поездки ----------

async def create_trip(
    session: AsyncSession, *, driver_id: int, from_place: str, to_place: str,
    depart_at: datetime, car: str, seats: int, price: int, currency: str,
    takes_parcels: bool, phone: str,
) -> Trip:
    if from_place == to_place:
        raise ServiceError("same_place")
    if not 1 <= seats <= MAX_SEATS:
        raise ServiceError("bad_seats")
    trip = Trip(
        driver_id=driver_id, from_place=from_place, to_place=to_place,
        depart_at=depart_at, car=car[:64], seats_total=seats, seats_free=seats,
        price=price, currency=currency, takes_parcels=takes_parcels, phone=phone,
    )
    session.add(trip)
    await session.flush()
    return trip


async def search_trips(
    session: AsyncSession, from_place: str, to_place: str, now: datetime,
    days: int | None, limit: int = 10, offset: int = 0,
) -> list[Trip]:
    """days=0 — сегодня, 1 — завтра, 3 — ближайшие 3 дня, None — все."""
    q = (
        select(Trip).join(User, User.id == Trip.driver_id)
        .where(
            Trip.from_place == from_place, Trip.to_place == to_place,
            Trip.status == "active", Trip.seats_free > 0,
            Trip.depart_at >= now, User.is_banned.is_(False),
        )
    )
    today = datetime.combine(now.date(), datetime.min.time())
    if days == 0:
        q = q.where(Trip.depart_at < today + timedelta(days=1))
    elif days == 1:
        q = q.where(Trip.depart_at >= today + timedelta(days=1),
                    Trip.depart_at < today + timedelta(days=2))
    elif days is not None:
        q = q.where(Trip.depart_at < today + timedelta(days=days))
    q = q.order_by(Trip.depart_at).limit(limit).offset(offset)
    return list((await session.scalars(q)).all())


async def driver_trips(session: AsyncSession, driver_id: int, now: datetime) -> list[Trip]:
    q = (
        select(Trip)
        .where(Trip.driver_id == driver_id, Trip.status == "active",
               Trip.depart_at >= now - timedelta(hours=12))
        .order_by(Trip.depart_at)
    )
    return list((await session.scalars(q)).all())


async def trip_bookings(session: AsyncSession, trip_id: int) -> list[tuple[Booking, User]]:
    q = (
        select(Booking, User).join(User, User.id == Booking.passenger_id)
        .where(Booking.trip_id == trip_id, Booking.status.in_(["pending", "confirmed"]))
        .order_by(Booking.id)
    )
    return [(b, u) for b, u in (await session.execute(q)).all()]


async def cancel_trip(session: AsyncSession, trip_id: int, driver_id: int) -> tuple[Trip, list[Booking]]:
    trip = await session.get(Trip, trip_id)
    if trip is None or trip.driver_id != driver_id or trip.status != "active":
        raise ServiceError("not_found")
    trip.status = "cancelled"
    bookings = list((await session.scalars(
        select(Booking).where(Booking.trip_id == trip_id,
                              Booking.status.in_(["pending", "confirmed"]))
    )).all())
    for b in bookings:
        b.status = "cancelled"
    return trip, bookings


async def count_upcoming_trips(session: AsyncSession, now: datetime, days: int = 7) -> int:
    q = (select(func.count(Trip.id)).join(User, User.id == Trip.driver_id)
         .where(Trip.status == "active", Trip.seats_free > 0, Trip.depart_at >= now,
                Trip.depart_at < now + timedelta(days=days), User.is_banned.is_(False)))
    return await session.scalar(q) or 0


async def upcoming_trips(session: AsyncSession, now: datetime, limit: int = 6) -> list[Trip]:
    """Ближайшие поездки по всем направлениям — для главного экрана приложения."""
    q = (select(Trip).join(User, User.id == Trip.driver_id)
         .where(Trip.status == "active", Trip.seats_free > 0, Trip.depart_at >= now,
                User.is_banned.is_(False))
         .order_by(Trip.depart_at).limit(limit))
    return list((await session.scalars(q)).all())


async def active_booking(session: AsyncSession, trip_id: int, passenger_id: int) -> Booking | None:
    return await session.scalar(
        select(Booking).where(Booking.trip_id == trip_id, Booking.passenger_id == passenger_id,
                              Booking.status.in_(["pending", "confirmed"])))


async def count_driver_trips(session: AsyncSession, driver_id: int) -> int:
    """Сколько поездок водитель опубликовал (кроме удалённых модератором)."""
    q = select(func.count(Trip.id)).where(Trip.driver_id == driver_id, Trip.status != "deleted")
    return await session.scalar(q) or 0


# ---------- брони ----------

async def request_booking(
    session: AsyncSession, trip_id: int, passenger_id: int, seats: int, now: datetime
) -> tuple[Booking, Trip]:
    trip = await session.get(Trip, trip_id)
    if trip is None or trip.status != "active":
        raise ServiceError("not_found")
    if trip.driver_id == passenger_id:
        raise ServiceError("own")
    if trip.depart_at < now:
        raise ServiceError("departed")
    if seats < 1 or seats > trip.seats_free:
        raise ServiceError("no_seats")
    existing = await session.scalar(
        select(Booking.id).where(
            Booking.trip_id == trip_id, Booking.passenger_id == passenger_id,
            Booking.status.in_(["pending", "confirmed"]),
        )
    )
    if existing:
        raise ServiceError("duplicate")
    booking = Booking(trip_id=trip_id, passenger_id=passenger_id, seats=seats)
    session.add(booking)
    await session.flush()
    return booking, trip


async def confirm_booking(session: AsyncSession, booking_id: int, driver_id: int) -> tuple[Booking, Trip]:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ServiceError("not_found")
    trip = await session.get(Trip, booking.trip_id)
    if trip is None or trip.driver_id != driver_id:
        raise ServiceError("not_found")
    if booking.status != "pending" or trip.status != "active":
        raise ServiceError("already")
    # Атомарно уменьшаем места: защищает от двойного подтверждения.
    res = await session.execute(
        update(Trip)
        .where(Trip.id == trip.id, Trip.seats_free >= booking.seats)
        .values(seats_free=Trip.seats_free - booking.seats)
        .execution_options(synchronize_session=False)
    )
    if res.rowcount != 1:
        raise ServiceError("no_seats")
    booking.status = "confirmed"
    await session.refresh(trip)
    return booking, trip


async def reject_booking(session: AsyncSession, booking_id: int, driver_id: int) -> tuple[Booking, Trip]:
    booking = await session.get(Booking, booking_id)
    if booking is None:
        raise ServiceError("not_found")
    trip = await session.get(Trip, booking.trip_id)
    if trip is None or trip.driver_id != driver_id:
        raise ServiceError("not_found")
    if booking.status != "pending":
        raise ServiceError("already")
    booking.status = "rejected"
    return booking, trip


async def cancel_booking(session: AsyncSession, booking_id: int, passenger_id: int) -> tuple[Booking, Trip]:
    booking = await session.get(Booking, booking_id)
    if booking is None or booking.passenger_id != passenger_id:
        raise ServiceError("not_found")
    if booking.status not in ("pending", "confirmed"):
        raise ServiceError("already")
    trip = await session.get(Trip, booking.trip_id)
    if booking.status == "confirmed":
        await session.execute(
            update(Trip).where(Trip.id == trip.id)
            .values(seats_free=Trip.seats_free + booking.seats)
            .execution_options(synchronize_session=False)
        )
        await session.refresh(trip)
    booking.status = "cancelled"
    return booking, trip


async def passenger_bookings(session: AsyncSession, passenger_id: int, now: datetime) -> list[tuple[Booking, Trip]]:
    q = (
        select(Booking, Trip).join(Trip, Trip.id == Booking.trip_id)
        .where(Booking.passenger_id == passenger_id,
               Booking.status.in_(["pending", "confirmed"]),
               Trip.status == "active",
               Trip.depart_at >= now - timedelta(hours=12))
        .order_by(Trip.depart_at)
    )
    return [(b, t) for b, t in (await session.execute(q)).all()]


# ---------- статус дороги ----------

async def add_report(
    session: AsyncSession, *, user_id: int, segment: str, status: str,
    photo_file_id: str | None, comment: str | None, now: datetime,
) -> RoadReport:
    recent = await session.scalar(
        select(RoadReport.id).where(
            RoadReport.user_id == user_id, RoadReport.segment == segment,
            RoadReport.created_at > now - REPORT_COOLDOWN,
        )
    )
    if recent:
        raise ServiceError("too_often")
    report = RoadReport(
        segment=segment, user_id=user_id, status=status,
        photo_file_id=photo_file_id, comment=(comment or None) and comment[:200],
        created_at=now,
    )
    session.add(report)
    await session.flush()
    return report


def _visible_reports():
    return (
        select(RoadReport).join(User, User.id == RoadReport.user_id)
        .where(RoadReport.is_deleted.is_(False), User.is_banned.is_(False))
    )


async def latest_reports(session: AsyncSession) -> dict[str, RoadReport]:
    """Последний отчёт по каждому участку."""
    reports = (await session.scalars(
        _visible_reports().order_by(RoadReport.created_at.desc()).limit(500)
    )).all()
    result: dict[str, RoadReport] = {}
    for r in reports:
        result.setdefault(r.segment, r)
    return result


async def segment_reports(session: AsyncSession, segment: str, limit: int = 5) -> list[RoadReport]:
    q = (_visible_reports().where(RoadReport.segment == segment)
         .order_by(RoadReport.created_at.desc()).limit(limit))
    return list((await session.scalars(q)).all())


def is_stale(report: RoadReport, now: datetime) -> bool:
    return now - report.created_at > REPORT_STALE_AFTER


# ---------- посылки ----------

async def create_parcel(
    session: AsyncSession, *, sender_id: int, from_place: str, to_place: str,
    until_date: date, description: str, size: str,
) -> Parcel:
    if from_place == to_place:
        raise ServiceError("same_place")
    parcel = Parcel(sender_id=sender_id, from_place=from_place, to_place=to_place,
                    until_date=until_date, description=description[:100], size=size)
    session.add(parcel)
    await session.flush()
    return parcel


def _open_parcels(from_place: str, to_place: str, today: date):
    return (
        select(Parcel).join(User, User.id == Parcel.sender_id)
        .where(Parcel.from_place == from_place, Parcel.to_place == to_place,
               Parcel.status == "open", Parcel.until_date >= today,
               User.is_banned.is_(False))
    )


async def parcels_on_route(session: AsyncSession, from_place: str, to_place: str,
                           today: date, limit: int = 10, offset: int = 0) -> list[Parcel]:
    q = _open_parcels(from_place, to_place, today).order_by(Parcel.until_date).limit(limit).offset(offset)
    return list((await session.scalars(q)).all())


async def count_parcels_on_route(session: AsyncSession, from_place: str, to_place: str, today: date) -> int:
    sub = _open_parcels(from_place, to_place, today).subquery()
    return await session.scalar(select(func.count()).select_from(sub)) or 0


async def count_open_parcels(session: AsyncSession, today: date) -> int:
    q = (select(func.count(Parcel.id)).join(User, User.id == Parcel.sender_id)
         .where(Parcel.status == "open", Parcel.until_date >= today, User.is_banned.is_(False)))
    return await session.scalar(q) or 0


async def my_parcels(session: AsyncSession, sender_id: int, today: date) -> list[Parcel]:
    q = (select(Parcel)
         .where(Parcel.sender_id == sender_id, Parcel.status.in_(["open", "matched"]),
                Parcel.until_date >= today)
         .order_by(Parcel.until_date))
    return list((await session.scalars(q)).all())


async def close_parcel(session: AsyncSession, parcel_id: int, sender_id: int) -> Parcel:
    parcel = await session.get(Parcel, parcel_id)
    if parcel is None or parcel.sender_id != sender_id or parcel.status == "closed":
        raise ServiceError("not_found")
    parcel.status = "closed"
    return parcel


async def offer_parcel(session: AsyncSession, parcel_id: int, driver_id: int) -> tuple[ParcelOffer, Parcel]:
    parcel = await session.get(Parcel, parcel_id)
    if parcel is None or parcel.status != "open":
        raise ServiceError("closed")
    if parcel.sender_id == driver_id:
        raise ServiceError("own")
    dup = await session.scalar(
        select(ParcelOffer.id).where(ParcelOffer.parcel_id == parcel_id,
                                     ParcelOffer.driver_id == driver_id)
    )
    if dup:
        raise ServiceError("duplicate")
    offer = ParcelOffer(parcel_id=parcel_id, driver_id=driver_id)
    session.add(offer)
    await session.flush()
    return offer, parcel


async def answer_offer(session: AsyncSession, offer_id: int, sender_id: int,
                       accept: bool) -> tuple[ParcelOffer, Parcel, list[ParcelOffer]]:
    """Ответ отправителя. При согласии остальные отклики отклоняются (возвращаются)."""
    offer = await session.get(ParcelOffer, offer_id)
    if offer is None:
        raise ServiceError("not_found")
    parcel = await session.get(Parcel, offer.parcel_id)
    if parcel is None or parcel.sender_id != sender_id:
        raise ServiceError("not_found")
    if offer.status != "pending":
        raise ServiceError("already")
    if accept:
        if parcel.status != "open":
            raise ServiceError("closed")
        offer.status = "accepted"
        parcel.status = "matched"
        others = list((await session.scalars(
            select(ParcelOffer).where(ParcelOffer.parcel_id == parcel.id,
                                      ParcelOffer.id != offer.id,
                                      ParcelOffer.status == "pending")
        )).all())
        for o in others:
            o.status = "declined"
        return offer, parcel, others
    offer.status = "declined"
    return offer, parcel, []


# ---------- жалобы и модерация ----------

async def resolve_target(session: AsyncSession, object_type: str, object_id: int):
    """Возвращает (объект, id автора) или (None, None)."""
    if object_type == "trip":
        obj = await session.get(Trip, object_id)
        return obj, obj and obj.driver_id
    if object_type == "parcel":
        obj = await session.get(Parcel, object_id)
        return obj, obj and obj.sender_id
    if object_type == "report":
        obj = await session.get(RoadReport, object_id)
        return obj, obj and obj.user_id
    if object_type == "listing":
        obj = await session.get(Listing, object_id)
        return obj, obj and obj.user_id
    return None, None


async def add_complaint(session: AsyncSession, *, reporter_id: int, object_type: str,
                        object_id: int, reason: str) -> Complaint:
    obj, target = await resolve_target(session, object_type, object_id)
    if obj is None:
        raise ServiceError("not_found")
    if target == reporter_id:
        raise ServiceError("self")
    dup = await session.scalar(
        select(Complaint.id).where(Complaint.reporter_id == reporter_id,
                                   Complaint.object_type == object_type,
                                   Complaint.object_id == object_id)
    )
    if dup:
        raise ServiceError("duplicate")
    c = Complaint(reporter_id=reporter_id, target_user_id=target,
                  object_type=object_type, object_id=object_id, reason=reason)
    session.add(c)
    await session.flush()
    return c


async def open_complaints(session: AsyncSession, limit: int = 10) -> list[Complaint]:
    q = select(Complaint).where(Complaint.status == "open").order_by(Complaint.id).limit(limit)
    return list((await session.scalars(q)).all())


async def delete_object(session: AsyncSession, object_type: str, object_id: int) -> None:
    obj, _ = await resolve_target(session, object_type, object_id)
    if obj is None:
        return
    if object_type == "trip":
        obj.status = "deleted"
        await session.execute(
            update(Booking).where(Booking.trip_id == object_id,
                                  Booking.status.in_(["pending", "confirmed"]))
            .values(status="cancelled")
        )
    elif object_type == "parcel":
        obj.status = "closed"
    elif object_type == "report":
        obj.is_deleted = True
    elif object_type == "listing":
        obj.status = "removed"  # фото удалит фоновая задача


async def resolve_complaint(session: AsyncSession, complaint_id: int, action: str) -> Complaint:
    c = await session.get(Complaint, complaint_id)
    if c is None or c.status != "open":
        raise ServiceError("already")
    if action == "ban":
        await set_ban(session, c.target_user_id, True)
        await delete_object(session, c.object_type, c.object_id)
    elif action == "delete":
        await delete_object(session, c.object_type, c.object_id)
    c.status = "resolved"
    return c


async def stats(session: AsyncSession, now: datetime) -> dict[str, int]:
    return {
        "users": await session.scalar(select(func.count(User.id))) or 0,
        "trips": await session.scalar(select(func.count(Trip.id)).where(
            Trip.status == "active", Trip.depart_at >= now)) or 0,
        "parcels": await session.scalar(select(func.count(Parcel.id)).where(
            Parcel.status == "open", Parcel.until_date >= now.date())) or 0,
        "reports": await session.scalar(select(func.count(RoadReport.id)).where(
            RoadReport.created_at >= now - timedelta(hours=24))) or 0,
    }


# ---------- аккаунт в приложении ----------

async def get_account(session: AsyncSession, user_id: int) -> Account | None:
    return await session.get(Account, user_id)


ROLE_NONE = ""  # аккаунт есть (например, номер уже подтверждён), но роль ещё не выбрана


def person_ready(account: Account | None, identity: Identity | None) -> bool:
    """Зарегистрирован любой пользователь: номер подтверждён и указаны настоящие имя и фамилия."""
    return bool(account and account.phone_verified and identity is not None)


def driver_ready(account: Account | None, identity: Identity | None, profile: DriverProfile | None) -> bool:
    """Водителем становятся только после всех шагов: номер, имя и машина."""
    return person_ready(account, identity) and profile is not None


async def registration(session: AsyncSession, user_id: int
                       ) -> tuple[Account | None, Identity | None, DriverProfile | None]:
    return (await session.get(Account, user_id), await session.get(Identity, user_id),
            await session.get(DriverProfile, user_id))


async def is_registered(session: AsyncSession, user_id: int) -> bool:
    account, identity, _ = await registration(session, user_id)
    return person_ready(account, identity)


NAME_RE = re.compile(r"^[^\W\d_]+(?:[ '’-][^\W\d_]+)*$")


def clean_name(value: str) -> str:
    value = " ".join(str(value).split())
    return value[:1].upper() + value[1:]


async def save_identity(session: AsyncSession, user_id: int, first_name: str, last_name: str) -> Identity:
    """Имя и фамилия — только буквы (любой алфавит), дефис и апостроф, 2–32 символа."""
    account = await session.get(Account, user_id)
    if account is None or not account.phone_verified:
        raise ServiceError("phone_required")
    first, last = clean_name(first_name), clean_name(last_name)
    for v in (first, last):
        if not 2 <= len(v) <= 32 or not NAME_RE.match(v):
            raise ServiceError("bad_name")
    identity = await session.get(Identity, user_id)
    if identity is None:
        identity = Identity(user_id=user_id, first_name=first, last_name=last)
        session.add(identity)
    else:
        identity.first_name, identity.last_name = first, last
        identity.updated_at = local_now()
    await session.flush()
    return identity


def short_name(identity: Identity | None, user: User) -> str:
    """«Давлат Ш.» — до подтверждения брони. Без регистрации — первое слово имени из Telegram."""
    if identity is None:
        return (user.name or "—").split(" ")[0]
    return f"{identity.first_name} {identity.last_name[:1]}."


def full_name(identity: Identity | None, user: User) -> str:
    return f"{identity.first_name} {identity.last_name}" if identity else (user.name or "—")


async def register(session: AsyncSession, user_id: int, role: str) -> Account:
    """Выбор роли «Пассажир» при первом входе и переключатель «Пассажир / Водитель» потом.
    Режим водителя включается только после регистрации водителя (номер + машина)."""
    if role not in ("passenger", "driver"):
        raise ServiceError("bad_role")
    account, identity, profile = await registration(session, user_id)
    if not person_ready(account, identity):
        raise ServiceError("register_required")
    if role == "driver" and not driver_ready(account, identity, profile):
        raise ServiceError("driver_incomplete")
    if account is None:
        account = Account(user_id=user_id, role=role)
        session.add(account)
    account.role = role
    await session.flush()
    return account


async def verify_phone(session: AsyncSession, user: User, phone: str) -> Account:
    """Номер, который Telegram передал с аккаунта пользователя, — считается подтверждённым."""
    account = await session.get(Account, user.id)
    if account is None:
        account = Account(user_id=user.id, role=ROLE_NONE)
        session.add(account)
    user.phone = phone
    account.phone_verified = True
    await session.flush()
    return account


async def save_driver_profile(session: AsyncSession, user_id: int, *, car_model: str, car_color: str,
                              plate: str, seats: int, license_year: int, today: date) -> DriverProfile:
    account, identity, _ = await registration(session, user_id)
    if not person_ready(account, identity):
        raise ServiceError("register_required")
    car_model, car_color = car_model.strip()[:48], car_color.strip()[:24]
    plate = " ".join(plate.upper().split())[:16]
    if not car_model or not car_color or len(plate) < 4:
        raise ServiceError("bad_profile")
    if not 1 <= seats <= MAX_SEATS - 1:
        raise ServiceError("bad_seats")
    if not FIRST_LICENSE_YEAR <= license_year <= today.year:
        raise ServiceError("bad_year")
    profile = await session.get(DriverProfile, user_id)
    if profile is None:
        profile = DriverProfile(user_id=user_id, car_model=car_model, car_color=car_color, plate=plate,
                                seats=seats, license_year=license_year)
        session.add(profile)
    else:
        profile.car_model, profile.car_color, profile.plate = car_model, car_color, plate
        profile.seats, profile.license_year = seats, license_year
    profile.updated_at = datetime.combine(today, datetime.min.time())
    account.role = "driver"  # последний шаг регистрации водителя включает режим водителя
    await session.flush()
    return profile


async def publish_trip(session: AsyncSession, user: User, *, from_place: str, to_place: str,
                       depart_at: datetime, seats: int, price: int, takes_parcels: bool,
                       now: datetime) -> Trip:
    """Поездка из приложения: машина и телефон берутся из профиля водителя."""
    account = await session.get(Account, user.id)
    profile = await session.get(DriverProfile, user.id)
    if account is None or not account.phone_verified or not user.phone:
        raise ServiceError("phone_required")
    if profile is None:
        raise ServiceError("profile_required")
    if depart_at < now or depart_at > now + timedelta(days=MAX_DAYS_AHEAD):
        raise ServiceError("bad_date")
    if not 0 < price <= MAX_PRICE:
        raise ServiceError("bad_price")
    return await create_trip(
        session, driver_id=user.id, from_place=from_place, to_place=to_place, depart_at=depart_at,
        car=f"{profile.car_model}, {profile.car_color}", seats=seats, price=price,
        currency=user.currency, takes_parcels=takes_parcels, phone=user.phone)

