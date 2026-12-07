import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import InlineKeyboardMarkup

log = logging.getLogger(__name__)


async def notify(bot: Bot, user_id: int, text: str,
                 reply_markup: InlineKeyboardMarkup | None = None) -> bool:
    """Отправить уведомление; если пользователь заблокировал бота — не падать."""
    try:
        await bot.send_message(user_id, text, reply_markup=reply_markup)
        return True
    except TelegramAPIError as e:
        log.warning("notify failed user=%s: %s", user_id, e)
        return False
