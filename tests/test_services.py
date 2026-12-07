from datetime import date, datetime, timedelta

import pytest

from pamirgo import services as s
from pamirgo.models import Trip

NOW = datetime(2026, 12, 7, 10, 0)


async def make_users(session, *ids):
    return [await s.get_or_create_user(session, i, f"User{i}", None) for i in ids]


async def make_trip(session, driver_id=1, seats=3, depart=NOW + timedelta(hours=20), **kw):
    params = dict(driver_id=driver_id, from_place="dushanbe", to_place="khorog", depart_at=depart,
                  car="Prado", seats=seats, price=450, currency="TJS", takes_parcels=True,
                  phone="+992931234567")
    params.update(kw)
    return await s.create_trip(session, **params)


async def test_create_trip_validates(session):
    await make_users(session, 1)
    with pytest.raises(s.ServiceError) as e:
        await make_trip(session, to_place="dushanbe")
    assert e.value.code == "same_place"
    with pytest.raises(s.ServiceError):
        await make_trip(session, seats=0)


async def test_search_filters_by_day_and_status(session):
    await make_users(session, 1, 2)
    today = await make_trip(session, depart=NOW + timedelta(hours=2))
    tomorrow = await make_trip(session, depart=NOW + timedelta(days=1))
    later = await make_trip(session, depart=NOW + timedelta(days=5))
    await make_trip(session, depart=NOW - timedelta(hours=1))  # уже ушла
    await make_trip(session, to_place="rushan")  # другое направление

    ids = lambda trips: [x.id for x in trips]
    assert ids(await s.search_trips(session, "dushanbe", "khorog", NOW, 0)) == [today.id]
    assert ids(await s.search_trips(session, "dushanbe", "khorog", NOW, 1)) == [tomorrow.id]
    assert ids(await s.search_trips(session, "dushanbe", "khorog", NOW, 3)) == [today.id, tomorrow.id]
    assert ids(await s.search_trips(session, "dushanbe", "khorog", NOW, None)) == [
        today.id, tomorrow.id, later.id]

    await s.set_ban(session, 1, True)
    assert await s.search_trips(session, "dushanbe", "khorog", NOW, None) == []


async def test_booking_flow_decrements_and_restores_seats(session):
    await make_users(session, 1, 2, 3)
    trip = await make_trip(session, seats=3)

    b, _ = await s.request_booking(session, trip.id, 2, 2, NOW)
    assert b.status == "pending"
    assert trip.seats_free == 3  # места списываются только после подтверждения

    with pytest.raises(s.ServiceError) as e:
        await s.request_booking(session, trip.id, 2, 1, NOW)
    assert e.value.code == "duplicate"
    with pytest.raises(s.ServiceError) as e:
        await s.request_booking(session, trip.id, 1, 1, NOW)
    assert e.value.code == "own"

    with pytest.raises(s.ServiceError):
        await s.confirm_booking(session, b.id, driver_id=3)  # чужой водитель
    b, trip = await s.confirm_booking(session, b.id, driver_id=1)
    assert b.status == "confirmed" and trip.seats_free == 1

    with pytest.raises(s.ServiceError) as e:
        await s.confirm_booking(session, b.id, driver_id=1)
    assert e.value.code == "already"

    b3, _ = await s.request_booking(session, trip.id, 3, 1, NOW)
    with pytest.raises(s.ServiceError) as e:
        await s.request_booking(session, trip.id, 3, 5, NOW)

    b, trip = await s.cancel_booking(session, b.id, passenger_id=2)
    assert b.status == "cancelled" and trip.seats_free == 3


async def test_confirm_fails_when_seats_taken(session):
    await make_users(session, 1, 2, 3)
    trip = await make_trip(session, seats=2)
    b2, _ = await s.request_booking(session, trip.id, 2, 2, NOW)
    b3, _ = await s.request_booking(session, trip.id, 3, 2, NOW)
    await s.confirm_booking(session, b2.id, 1)
    with pytest.raises(s.ServiceError) as e:
        await s.confirm_booking(session, b3.id, 1)
    assert e.value.code == "no_seats"
    assert (await session.get(Trip, trip.id)).seats_free == 0
    # поездка без мест пропадает из поиска
    assert await s.search_trips(session, "dushanbe", "khorog", NOW, None) == []


async def test_booking_departed_trip(session):
    await make_users(session, 1, 2)
    trip = await make_trip(session, depart=NOW - timedelta(minutes=5))
    with pytest.raises(s.ServiceError) as e:
        await s.request_booking(session, trip.id, 2, 1, NOW)
    assert e.value.code == "departed"


async def test_cancel_trip_returns_affected_bookings(session):
    await make_users(session, 1, 2, 3)
    trip = await make_trip(session)
    b2, _ = await s.request_booking(session, trip.id, 2, 1, NOW)
    b3, _ = await s.request_booking(session, trip.id, 3, 1, NOW)
    await s.confirm_booking(session, b2.id, 1)
    trip, affected = await s.cancel_trip(session, trip.id, 1)
    assert trip.status == "cancelled"
    assert {b.id for b in affected} == {b2.id, b3.id}
    assert await s.passenger_bookings(session, 2, NOW) == []


async def test_road_reports_cooldown_and_staleness(session):
    await make_users(session, 1, 2)
    r1 = await s.add_report(session, user_id=1, segment="rushan_khorog", status="closed",
                            photo_file_id=None, comment="Обвал", now=NOW - timedelta(hours=30))
    assert s.is_stale(r1, NOW)
    r2 = await s.add_report(session, user_id=1, segment="rushan_khorog", status="open",
                            photo_file_id="ph", comment=None, now=NOW - timedelta(minutes=40))
    assert not s.is_stale(r2, NOW)
    with pytest.raises(s.ServiceError) as e:
        await s.add_report(session, user_id=1, segment="rushan_khorog", status="hard",
                           photo_file_id=None, comment=None, now=NOW - timedelta(minutes=20))
    assert e.value.code == "too_often"
    # другой пользователь может отправить сразу
    r3 = await s.add_report(session, user_id=2, segment="rushan_khorog", status="hard",
                            photo_file_id=None, comment="x" * 300, now=NOW)
    assert len(r3.comment) == 200

    latest = await s.latest_reports(session)
    assert latest["rushan_khorog"].id == r3.id
    assert [r.id for r in await s.segment_reports(session, "rushan_khorog")] == [r3.id, r2.id, r1.id]


async def test_parcels_offer_and_accept(session):
    await make_users(session, 1, 2, 3)
    today = NOW.date()
    p = await s.create_parcel(session, sender_id=1, from_place="dushanbe", to_place="khorog",
                              until_date=today + timedelta(days=3), description="Лекарства", size="s")
    await s.create_parcel(session, sender_id=1, from_place="dushanbe", to_place="khorog",
                          until_date=today - timedelta(days=1), description="old", size="s")
    assert await s.count_parcels_on_route(session, "dushanbe", "khorog", today) == 1

    with pytest.raises(s.ServiceError) as e:
        await s.offer_parcel(session, p.id, 1)
    assert e.value.code == "own"
    o2, _ = await s.offer_parcel(session, p.id, 2)
    o3, _ = await s.offer_parcel(session, p.id, 3)
    with pytest.raises(s.ServiceError) as e:
        await s.offer_parcel(session, p.id, 2)
    assert e.value.code == "duplicate"

    with pytest.raises(s.ServiceError):
        await s.answer_offer(session, o2.id, sender_id=3, accept=True)
    offer, parcel, others = await s.answer_offer(session, o2.id, sender_id=1, accept=True)
    assert offer.status == "accepted" and parcel.status == "matched"
    assert [o.id for o in others] == [o3.id] and o3.status == "declined"
    assert await s.parcels_on_route(session, "dushanbe", "khorog", today) == []


async def test_complaints_and_moderation(session):
    await make_users(session, 1, 2)
    trip = await make_trip(session)
    with pytest.raises(s.ServiceError) as e:
        await s.add_complaint(session, reporter_id=1, object_type="trip", object_id=trip.id, reason="spam")
    assert e.value.code == "self"
    c = await s.add_complaint(session, reporter_id=2, object_type="trip", object_id=trip.id, reason="fraud")
    assert c.target_user_id == 1
    with pytest.raises(s.ServiceError) as e:
        await s.add_complaint(session, reporter_id=2, object_type="trip", object_id=trip.id, reason="spam")
    assert e.value.code == "duplicate"

    assert [x.id for x in await s.open_complaints(session)] == [c.id]
    await s.resolve_complaint(session, c.id, "ban")
    assert (await session.get(s.User, 1)).is_banned
    assert trip.status == "deleted"
    assert await s.open_complaints(session) == []
    with pytest.raises(s.ServiceError):
        await s.resolve_complaint(session, c.id, "dismiss")


async def test_delete_report_hides_it(session):
    await make_users(session, 1, 2)
    r = await s.add_report(session, user_id=1, segment="khorog_murgab", status="hard",
                           photo_file_id=None, comment=None, now=NOW)
    c = await s.add_complaint(session, reporter_id=2, object_type="report", object_id=r.id, reason="spam")
    await s.resolve_complaint(session, c.id, "delete")
    assert await s.segment_reports(session, "khorog_murgab") == []


async def test_stats(session):
    await make_users(session, 1)
    await make_trip(session)
    st = await s.stats(session, NOW)
    assert st == {"users": 1, "trips": 1, "parcels": 0, "reports": 0}
