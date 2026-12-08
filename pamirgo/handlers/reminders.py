"""Кнопки под напоминанием о поездке: «Еду» и «Отменить бронь»."""

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from ..events import booking_cancelled
from ..i18n import t
from ..models import Booking, User
from ..services import ServiceError, cancel_booking

router = Router(name="reminders")


@router.callback_query(F.data.startswith("rm:"))
async def answer(cb: CallbackQuery, session: AsyncSession, bot: Bot, user: User, lang: str) -> None:
    _, action, booking_id = cb.data.split(":")
    booking = await session.get(Booking, int(booking_id))
    if booking is None or booking.passenger_id != user.id:
        return await cb.answer(t(lang, "bk.err.not_found"), show_alert=True)
    if action == "ok":
        if booking.status != "confirmed":
            return await cb.answer(t(lang, "bk.err.already"), show_alert=True)
        await cb.answer(t(lang, "rm.ok"), show_alert=True)
        await cb.message.edit_reply_markup(reply_markup=None)
        return
    try:
        booking, trip = await cancel_booking(session, booking.id, user.id)
    except ServiceError:
        return await cb.answer(t(lang, "bk.err.already"), show_alert=True)
    await booking_cancelled(bot, session, user, booking, trip)
    await cb.answer(t(lang, "rm.cancelled"), show_alert=True)
    await cb.message.edit_reply_markup(reply_markup=None)
