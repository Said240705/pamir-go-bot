from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .timeutil import local_now


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # Telegram ID
    name: Mapped[str] = mapped_column(String(128), default="")
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lang: Mapped[str | None] = mapped_column(String(8), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), default="TJS")
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Trip(Base):
    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    from_place: Mapped[str] = mapped_column(String(32), index=True)
    to_place: Mapped[str] = mapped_column(String(32), index=True)
    depart_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    car: Mapped[str] = mapped_column(String(64))
    seats_total: Mapped[int] = mapped_column(Integer)
    seats_free: Mapped[int] = mapped_column(Integer)
    price: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="TJS")
    takes_parcels: Mapped[bool] = mapped_column(Boolean, default=False)
    phone: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(16), default="active")  # active/cancelled/deleted
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Booking(Base):
    __tablename__ = "bookings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    trip_id: Mapped[int] = mapped_column(ForeignKey("trips.id"), index=True)
    passenger_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    seats: Mapped[int] = mapped_column(Integer)
    # pending/confirmed/rejected/cancelled
    status: Mapped[str] = mapped_column(String(16), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class RoadReport(Base):
    __tablename__ = "road_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment: Mapped[str] = mapped_column(String(48), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16))  # open/hard/closed
    photo_file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    comment: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now, index=True)


class Parcel(Base):
    __tablename__ = "parcels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    from_place: Mapped[str] = mapped_column(String(32), index=True)
    to_place: Mapped[str] = mapped_column(String(32), index=True)
    until_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(128))
    size: Mapped[str] = mapped_column(String(2))
    status: Mapped[str] = mapped_column(String(16), default="open")  # open/matched/closed
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class ParcelOffer(Base):
    __tablename__ = "parcel_offers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    parcel_id: Mapped[int] = mapped_column(ForeignKey("parcels.id"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending/accepted/declined
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Complaint(Base):
    __tablename__ = "complaints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    object_type: Mapped[str] = mapped_column(String(16))  # trip/parcel/report
    object_id: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), default="open")  # open/resolved
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Account(Base):
    """Регистрация в приложении: выбранная роль и подтверждённый номер.

    Отдельная таблица, а не новые колонки в users: create_all добавляет новые таблицы
    в существующую базу сам, без миграций.
    """
    __tablename__ = "accounts"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role: Mapped[str] = mapped_column(String(16), default="passenger")  # passenger/driver
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class DriverProfile(Base):
    __tablename__ = "driver_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    car_model: Mapped[str] = mapped_column(String(48))
    car_color: Mapped[str] = mapped_column(String(24))
    plate: Mapped[str] = mapped_column(String(16))
    seats: Mapped[int] = mapped_column(Integer)
    license_year: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Identity(Base):
    """Настоящие имя и фамилия: в Telegram многие пишут ник. До подтверждения брони видно «Имя Ф.»."""
    __tablename__ = "identities"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    first_name: Mapped[str] = mapped_column(String(32))
    last_name: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Review(Base):
    """Оценка после поездки: пассажир — водителю, водитель — пассажиру. Одна на бронь от каждой стороны."""
    __tablename__ = "reviews"
    __table_args__ = (UniqueConstraint("booking_id", "author_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    target_role: Mapped[str] = mapped_column(String(16))  # driver/passenger — за что оценка
    stars: Mapped[int] = mapped_column(Integer)  # 1..5; «не пришёл» = 1
    no_show: Mapped[bool] = mapped_column(Boolean, default=False)
    text: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class RouteAlert(Base):
    """«Сообщить, когда появится поездка» — одно уведомление и подписка закрывается."""
    __tablename__ = "route_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    from_place: Mapped[str] = mapped_column(String(32))
    to_place: Mapped[str] = mapped_column(String(32))
    day: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active/done/deleted
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Notice(Base):
    """Какие разовые сообщения уже отправлены (напоминание, просьба оценить) — чтобы не повторять."""
    __tablename__ = "notices"

    kind: Mapped[str] = mapped_column(String(16), primary_key=True)
    ref_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Listing(Base):
    """Объявление на доске: жильё, продам/куплю, работа, услуги. Живёт 30 дней, автор может продлить."""
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    category: Mapped[str] = mapped_column(String(16), index=True)
    place: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(String(1000), default="")
    # Заголовок и текст в нижнем регистре: SQLite не умеет lower() для кириллицы.
    search: Mapped[str] = mapped_column(String(1100), default="")
    price: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None — «договорная»
    currency: Mapped[str] = mapped_column(String(3), default="TJS")
    show_phone: Mapped[bool] = mapped_column(Boolean, default=True)
    # draft — черновик модератора; pending — ждёт проверки; fix — модератор вернул на доработку;
    # active — опубликовано; closed — снято автором, archived — «удалено» автором (оба в архиве, можно вернуть);
    # removed — отклонено или скрыто модератором; deleted — удалено насовсем
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    # Поля ниже добавлены позже: в старой базе их добавляет db.ensure_columns, поэтому все — nullable.
    subcat: Mapped[str | None] = mapped_column(String(24), nullable=True)
    district: Mapped[str | None] = mapped_column(String(32), nullable=True)
    attrs: Mapped[str | None] = mapped_column(String(500), nullable=True)  # JSON: комнаты, год, марка…
    contact_name: Mapped[str | None] = mapped_column(String(64), nullable=True)   # объявление за другого
    contact_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    by_mod: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    views: Mapped[int | None] = mapped_column(Integer, nullable=True)
    contacts: Mapped[int | None] = mapped_column(Integer, nullable=True)  # сколько раз открыли контакт
    bumped_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    mod_note: Mapped[str | None] = mapped_column(String(600), nullable=True)  # JSON: причины проверки
    sold: Mapped[str | None] = mapped_column(String(8), nullable=True)        # при снятии: here / other


class Photo(Base):
    """Фото объявления: файл в папке media рядом с базой. Метаданные (геометка) вырезаются при загрузке."""
    __tablename__ = "photos"

    name: Mapped[str] = mapped_column(String(40), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    listing_id: Mapped[int | None] = mapped_column(ForeignKey("listings.id"), nullable=True, index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class Setting(Base):
    """Настройки, которые админ меняет из бота с телефона (например, канал)."""
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    value: Mapped[str] = mapped_column(String(256))


class Favorite(Base):
    """Избранное: сердечко на объявлении."""
    __tablename__ = "favorites"

    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=local_now)


class ListingView(Base):
    """Кто уже смотрел объявление — счётчик просмотров считает человека один раз."""
    __tablename__ = "listing_views"

    listing_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)  # для «+N сегодня»
