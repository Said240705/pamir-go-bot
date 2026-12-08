"""Рейтинг и отзывы, подписки на маршруты, напоминания. Без Telegram — проверяется тестами."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Booking, Notice, Review, RouteAlert, Trip
from .services import MAX_DAYS_AHEAD, ServiceError

MIN_REVIEWS = 3                        # меньше — показываем «Новый», а не цифру
REVIEW_AFTER = timedelta(hours=6)      # оценить можно, когда поездка уже должна была закончиться
REVIEW_WINDOW = timedelta(days=14)     # и не позже двух недель
PROMPT_WINDOW = timedelta(days=3)      # просьбу оценить шлём только по свежим поездкам
REMIND_BEFORE = timedelta(hours=14)    # напоминание: за 14 часов до выезда...
REMIND_LAST = timedelta(hours=2)       # ...но не позже чем за 2 часа
QUIET_FROM, QUIET_TO = 22, 7           # ночью не пишем
MAX_ALERTS = 5
TEXT_LIMIT = 200


# ---------- рейтинг ----------

@dataclass
class Rating:
    avg: float | None   # None — оценок меньше MIN_REVIEWS
    count: int
    no_show: int

    def as_json(self) -> dict:
        return {"avg": self.avg, "count": self.count, "no_show": self.no_show}


async def ratings(session: AsyncSession, user_ids, role: str) -> dict[int, Rating]:
    ids = list(set(user_ids))
    out = {uid: Rating(None, 0, 0) for uid in ids}
    if not ids:
        return out
    q = (select(Review.target_id, func.avg(Review.stars), func.count(Review.id),
                func.sum(case((Review.no_show, 1), else_=0)))
         .where(Review.target_id.in_(ids), Review.target_role == role).group_by(Review.target_id))
    for uid, avg, count, no_show in (await session.execute(q)).all():
        out[uid] = Rating(round(float(avg), 1) if count >= MIN_REVIEWS else None, count, int(no_show or 0))
    return out


async def rating(session: AsyncSession, user_id: int, role: str) -> Rating:
    return (await ratings(session, [user_id], role))[user_id]


async def recent_reviews(session: AsyncSession, user_id: int, role: str, limit: int = 5) -> list[Review]:
    q = (select(Review).where(Review.target_id == user_id, Review.target_role == role, Review.text != "")
         .order_by(Review.created_at.desc()).limit(limit))
    return list((await session.scalars(q)).all())


# ---------- отзывы ----------

def _reviewable(trip: Trip, now: datetime) -> bool:
    return trip.status == "active" and trip.depart_at + REVIEW_AFTER <= now <= trip.depart_at + REVIEW_WINDOW


async def pending_reviews(session: AsyncSession, user_id: int, now: datetime) -> list[tuple[Booking, Trip, int, str]]:
    """Что пользователь может оценить: (бронь, поездка, кого, роль того, кого оцениваем)."""
    since, until = now - REVIEW_WINDOW, now - REVIEW_AFTER
    done = select(Review.booking_id).where(Review.author_id == user_id)
    base = (select(Booking, Trip).join(Trip, Trip.id == Booking.trip_id)
            .where(Booking.status == "confirmed", Trip.status == "active",
                   Trip.depart_at >= since, Trip.depart_at <= until, Booking.id.not_in(done))
            .order_by(Trip.depart_at.desc()))
    out = []
    for b, trip in (await session.execute(base.where(Booking.passenger_id == user_id))).all():
        out.append((b, trip, trip.driver_id, "driver"))
    for b, trip in (await session.execute(base.where(Trip.driver_id == user_id))).all():
        out.append((b, trip, b.passenger_id, "passenger"))
    return out


async def add_review(session: AsyncSession, author_id: int, booking_id: int, *, stars: int | None,
                     no_show: bool, text: str, now: datetime) -> Review:
    booking = await session.get(Booking, booking_id)
    trip = await session.get(Trip, booking.trip_id) if booking else None
    if booking is None or trip is None or booking.status != "confirmed":
        raise ServiceError("not_found")
    if author_id == booking.passenger_id:
        target, role = trip.driver_id, "driver"
    elif author_id == trip.driver_id:
        target, role = booking.passenger_id, "passenger"
    else:
        raise ServiceError("not_found")
    if not _reviewable(trip, now):
        raise ServiceError("too_early" if now < trip.depart_at + REVIEW_AFTER else "too_late")
    exists = await session.scalar(select(Review.id).where(Review.booking_id == booking_id,
                                                          Review.author_id == author_id))
    if exists:
        raise ServiceError("reviewed")
    if no_show:
        stars = 1
    if stars is None or not 1 <= stars <= 5:
        raise ServiceError("bad_stars")
    review = Review(booking_id=booking_id, author_id=author_id, target_id=target, target_role=role,
                    stars=stars, no_show=no_show, text=" ".join(str(text or "").split())[:TEXT_LIMIT])
    session.add(review)
    await session.flush()
    return review


# ---------- подписки на маршрут ----------

async def active_alerts(session: AsyncSession, user_id: int, today: date) -> list[RouteAlert]:
    q = (select(RouteAlert).where(RouteAlert.user_id == user_id, RouteAlert.status == "active",
                                  RouteAlert.day >= today).order_by(RouteAlert.day))
    return list((await session.scalars(q)).all())


async def add_alert(session: AsyncSession, user_id: int, from_place: str, to_place: str, day: date,
                    today: date) -> RouteAlert:
    if from_place == to_place:
        raise ServiceError("same_place")
    if not today <= day <= today + timedelta(days=MAX_DAYS_AHEAD):
        raise ServiceError("bad_date")
    current = await active_alerts(session, user_id, today)
    for a in current:
        if (a.from_place, a.to_place, a.day) == (from_place, to_place, day):
            return a
    if len(current) >= MAX_ALERTS:
        raise ServiceError("too_many_alerts")
    alert = RouteAlert(user_id=user_id, from_place=from_place, to_place=to_place, day=day)
    session.add(alert)
    await session.flush()
    return alert


async def delete_alert(session: AsyncSession, user_id: int, alert_id: int) -> None:
    alert = await session.get(RouteAlert, alert_id)
    if alert is None or alert.user_id != user_id:
        raise ServiceError("not_found")
    alert.status = "deleted"


async def take_alerts(session: AsyncSession, trip: Trip) -> list[RouteAlert]:
    """Подписки, которым подходит новая поездка. Каждая срабатывает один раз."""
    q = select(RouteAlert).where(
        RouteAlert.status == "active", RouteAlert.from_place == trip.from_place,
        RouteAlert.to_place == trip.to_place, RouteAlert.day == trip.depart_at.date(),
        RouteAlert.user_id != trip.driver_id)
    alerts = list((await session.scalars(q)).all())
    for a in alerts:
        a.status = "done"
    return alerts


# ---------- разовые сообщения ----------

async def mark_once(session: AsyncSession, kind: str, ref_id: int, user_id: int) -> bool:
    """True, если такое сообщение ещё не отправляли (и отмечаем, что отправили)."""
    if await session.get(Notice, (kind, ref_id, user_id)) is not None:
        return False
    session.add(Notice(kind=kind, ref_id=ref_id, user_id=user_id))
    await session.flush()
    return True


def quiet(now: datetime) -> bool:
    return now.hour >= QUIET_FROM or now.hour < QUIET_TO


async def due_reminders(session: AsyncSession, now: datetime) -> list[tuple[Booking, Trip]]:
    """Подтверждённые брони, выезд через 2–14 часов, напоминания ещё не было."""
    sent = select(Notice.ref_id).where(Notice.kind == "remind")
    q = (select(Booking, Trip).join(Trip, Trip.id == Booking.trip_id)
         .where(Booking.status == "confirmed", Trip.status == "active",
                Trip.depart_at > now + REMIND_LAST, Trip.depart_at <= now + REMIND_BEFORE,
                Booking.id.not_in(sent)))
    return [(b, t) for b, t in (await session.execute(q)).all()]


async def due_review_prompts(session: AsyncSession, now: datetime) -> list[tuple[Booking, Trip]]:
    """Свежие состоявшиеся поездки, по которым ещё не просили оценить."""
    sent = select(Notice.ref_id).where(Notice.kind == "rate")
    q = (select(Booking, Trip).join(Trip, Trip.id == Booking.trip_id)
         .where(Booking.status == "confirmed", Trip.status == "active",
                Trip.depart_at <= now - REVIEW_AFTER, Trip.depart_at >= now - PROMPT_WINDOW,
                Booking.id.not_in(sent)))
    return [(b, t) for b, t in (await session.execute(q)).all()]
