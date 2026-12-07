"""Форматирование текстов и клавиатуры."""

from datetime import date, datetime
from html import escape

from aiogram import F
from aiogram.types import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup,
)

from .i18n import all_variants, t
from .models import Parcel, RoadReport, Trip, User
from .places import PLACES, ROAD_EMOJI


# ---------- форматирование ----------

def place(lang: str, key: str) -> str:
    return t(lang, f"place.{key}")


def fmt_date(d: date | datetime) -> str:
    return d.strftime("%d.%m")


def fmt_time(d: datetime) -> str:
    return d.strftime("%H:%M")


def fmt_price(lang: str, price: int, currency: str) -> str:
    return f"{price} {t(lang, f'cur.{currency}')}"


def user_link(user: User) -> str:
    name = escape(user.name or "—")
    text = f'<a href="tg://user?id={user.id}">{name}</a>'
    if user.username:
        text += f" (@{escape(user.username)})"
    return text


def trip_card(lang: str, trip: Trip) -> str:
    return t(
        lang, "trip.card",
        frm=place(lang, trip.from_place), to=place(lang, trip.to_place),
        date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at),
        car=escape(trip.car), seats=trip.seats_free,
        price=fmt_price(lang, trip.price, trip.currency),
        parcels=t(lang, "btn.yes" if trip.takes_parcels else "btn.no"),
    )


def trip_button_text(lang: str, trip: Trip) -> str:
    return t(lang, "trip.btn", date=fmt_date(trip.depart_at), time=fmt_time(trip.depart_at),
             seats=trip.seats_free, price=fmt_price(lang, trip.price, trip.currency))


def parcel_card(lang: str, parcel: Parcel) -> str:
    return t(lang, "pc.card", frm=place(lang, parcel.from_place), to=place(lang, parcel.to_place),
             until=fmt_date(parcel.until_date), desc=escape(parcel.description),
             size=t(lang, f"size.{parcel.size}"))


def ago(lang: str, then: datetime, now: datetime) -> str:
    minutes = max(0, int((now - then).total_seconds() // 60))
    if minutes < 1:
        return t(lang, "ago.now")
    if minutes < 60:
        return t(lang, "ago.min", n=minutes)
    if minutes < 48 * 60:
        return t(lang, "ago.h", n=minutes // 60)
    return t(lang, "ago.d", n=minutes // (60 * 24))


def report_status(lang: str, report: RoadReport) -> str:
    return f"{ROAD_EMOJI[report.status]} {t(lang, f'road.status.{report.status}')}"


# ---------- клавиатуры ----------

def main_menu(lang: str) -> ReplyKeyboardMarkup:
    def b(key: str) -> KeyboardButton:
        return KeyboardButton(text=t(lang, key))
    return ReplyKeyboardMarkup(
        keyboard=[
            [b("btn.create_trip"), b("btn.find_trip")],
            [b("btn.road"), b("btn.parcels")],
            [b("btn.my"), b("btn.settings")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def cancel_row(lang: str) -> list[InlineKeyboardButton]:
    return [btn(t(lang, "btn.cancel"), "x")]


def kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grid(buttons: list[InlineKeyboardButton], cols: int = 2) -> list[list[InlineKeyboardButton]]:
    return [buttons[i:i + cols] for i in range(0, len(buttons), cols)]


def places_kb(lang: str, prefix: str, exclude: str | None = None) -> InlineKeyboardMarkup:
    buttons = [btn(place(lang, p), f"{prefix}:{p}") for p in PLACES if p != exclude]
    return kb(grid(buttons) + [cancel_row(lang)])


def yes_no_kb(lang: str, prefix: str) -> InlineKeyboardMarkup:
    return kb([[btn(t(lang, "btn.yes"), f"{prefix}:1"), btn(t(lang, "btn.no"), f"{prefix}:0")],
               cancel_row(lang)])


def numbers_kb(lang: str, prefix: str, upto: int, cols: int = 4) -> InlineKeyboardMarkup:
    buttons = [btn(str(i), f"{prefix}:{i}") for i in range(1, upto + 1)]
    return kb(grid(buttons, cols) + [cancel_row(lang)])


# Текст, который пользователь вводит в формах: не кнопка меню и не команда.
MENU_KEYS = ["btn.create_trip", "btn.find_trip", "btn.road", "btn.parcels", "btn.my", "btn.settings"]
MENU_TEXTS = set().union(*(all_variants(k) for k in MENU_KEYS))
TEXT_INPUT = F.text & ~F.text.in_(MENU_TEXTS) & ~F.text.startswith("/")
