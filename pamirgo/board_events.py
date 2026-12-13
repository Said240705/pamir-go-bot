"""Сообщения вокруг доски: модераторам — новое объявление на проверку и жалобы, автору — итог проверки.
Только тем, кого это касается: никаких рассылок."""

from html import escape

from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from .board import CATEGORY_EMOJI, moderator_ids
from .i18n import t
from .links import app_button
from .models import Listing, User
from .notify import notify
from .ui import btn, kb, user_link


async def staff_ids(session: AsyncSession, admin_ids: frozenset[int]) -> set[int]:
    return set(admin_ids) | await moderator_ids(session)


def listing_text(lang: str, x: Listing) -> str:
    price = "" if x.price is None else f" · {x.price} {t(lang, f'cur.{x.currency}')}"
    head = f"{CATEGORY_EMOJI.get(x.category, '📋')} <b>{escape(x.title)}</b>{price}"
    return f"{head}\n{escape(x.text[:400])}" if x.text else head


async def listing_pending(bot: Bot, session: AsyncSession, x: Listing, admin_ids: frozenset[int]) -> None:
    author = await session.get(User, x.user_id)
    for uid in await staff_ids(session, admin_ids):
        u = await session.get(User, uid)
        lang = (u and u.lang) or "ru"
        rows = [[btn(t(lang, "btn.approve"), f"mdr:approve:{x.id}"), btn(t(lang, "btn.reject"), f"mdr:reject:{x.id}")]]
        open_btn = app_button(t(lang, "btn.open_listing"), listing=x.id)
        if open_btn:
            rows.append([open_btn])
        await notify(bot, uid, t(lang, "mdr.new", content=listing_text(lang, x),
                                 author=f"{user_link(author)} [{author.id}]"), kb(rows))


async def listing_moderated(bot: Bot, session: AsyncSession, x: Listing, action: str) -> None:
    if action not in ("approve", "reject"):
        return
    u = await session.get(User, x.user_id)
    lang = (u and u.lang) or "ru"
    key = "bd.approved" if action == "approve" else "bd.rejected"
    button = app_button(t(lang, "btn.open_listing"), listing=x.id) if action == "approve" else None
    await notify(bot, x.user_id, t(lang, key, title=escape(x.title)), kb([[button]]) if button else None)
