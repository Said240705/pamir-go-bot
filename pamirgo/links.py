"""Кнопка «Открыть в приложении» в сообщениях бота. Адрес приложения задаётся при запуске (WEBAPP_URL)."""

from urllib.parse import urlencode

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

_app_url: str | None = None


def set_app_url(url: str | None) -> None:
    global _app_url
    _app_url = url.rstrip("/") if url else None


def app_url() -> str | None:
    return _app_url


def app_button(text: str, **query) -> InlineKeyboardButton | None:
    if not _app_url:
        return None
    url = f"{_app_url}/" + (f"?{urlencode(query)}" if query else "")
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))


def app_kb(text: str, **query) -> InlineKeyboardMarkup | None:
    button = app_button(text, **query)
    return InlineKeyboardMarkup(inline_keyboard=[[button]]) if button else None
