"""Канал с телефона: подключить (/channel), опубликовать пост (/news), статус рейса (/flight),
сводка объявлений (/digest). Всё — только для админов и с предпросмотром перед публикацией."""

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message, MessageOriginChannel
from sqlalchemy.ext.asyncio import AsyncSession

from ..board import get_setting, set_setting
from ..channel import channel_id, open_app_kb, post_digest
from ..i18n import t
from ..timeutil import local_now
from ..ui import btn, cancel_row, kb
from .common import show

router = Router(name="channel_admin")
FLIGHT = ("ok", "late", "no")


class ChannelSetup(StatesGroup):
    wait = State()


class NewsPost(StatesGroup):
    wait = State()
    confirm = State()


async def connect(bot: Bot, session: AsyncSession, chat: str | int, lang: str) -> str:
    """Проверяем, что бот — админ канала и может публиковать, и запоминаем канал."""
    try:
        info = await bot.get_chat(chat)
        member = await bot.get_chat_member(info.id, (await bot.me()).id)
    except TelegramAPIError:
        return t(lang, "chn.not_found")
    if info.type != "channel":
        return t(lang, "chn.not_channel")
    if member.status != "administrator" or not getattr(member, "can_post_messages", False):
        return t(lang, "chn.no_rights", title=info.title or "")
    await set_setting(session, "channel", str(info.id))
    return t(lang, "chn.connected", title=info.title or str(info.id))


@router.message(Command("channel"))
async def cmd_channel(message: Message, command: CommandObject, state: FSMContext, bot: Bot,
                      session: AsyncSession, lang: str, is_admin: bool, road_channel: str | None) -> None:
    if not is_admin:
        return
    await state.clear()
    arg = (command.args or "").strip()
    if arg:
        chat = int(arg) if arg.lstrip("-").isdigit() else arg if arg.startswith("@") else f"@{arg}"
        return await message.answer(await connect(bot, session, chat, lang))
    current = await channel_id(session, road_channel)
    await state.set_state(ChannelSetup.wait)
    await message.answer(t(lang, "chn.howto", current=current or t(lang, "chn.none")),
                         reply_markup=kb([cancel_row(lang)]))


@router.message(ChannelSetup.wait)
async def channel_forwarded(message: Message, state: FSMContext, bot: Bot, session: AsyncSession,
                            lang: str, is_admin: bool) -> None:
    if not is_admin:
        return
    origin = message.forward_origin
    if not isinstance(origin, MessageOriginChannel):
        return await message.answer(t(lang, "chn.forward_please"), reply_markup=kb([cancel_row(lang)]))
    await state.clear()
    await message.answer(await connect(bot, session, origin.chat.id, lang))


async def need_channel(message: Message, session: AsyncSession, lang: str, road_channel: str | None) -> str | None:
    channel = await channel_id(session, road_channel)
    if not channel:
        await message.answer(t(lang, "adm.post_none"))
    return channel


@router.message(Command("news"))
async def cmd_news(message: Message, state: FSMContext, session: AsyncSession, lang: str,
                   is_admin: bool, road_channel: str | None) -> None:
    if not is_admin:
        return
    await state.clear()
    if not await need_channel(message, session, lang, road_channel):
        return
    await state.set_state(NewsPost.wait)
    await message.answer(t(lang, "nw.ask"), reply_markup=kb([cancel_row(lang)]))


def confirm_kb(lang: str):
    return kb([[btn(t(lang, "nw.publish"), "nw:pub")], cancel_row(lang)])


@router.message(NewsPost.wait)
async def news_draft(message: Message, state: FSMContext, bot: Bot, lang: str, channel_lang: str,
                     is_admin: bool) -> None:
    if not is_admin:
        return
    if not (message.text or message.photo or message.video or message.document or message.animation):
        return await message.answer(t(lang, "nw.ask"), reply_markup=kb([cancel_row(lang)]))
    # предпросмотр: ровно так пост будет выглядеть в канале
    await bot.copy_message(message.chat.id, message.chat.id, message.message_id,
                           reply_markup=await open_app_kb(bot, channel_lang))
    await state.set_state(NewsPost.confirm)
    await state.update_data(kind="copy", chat=message.chat.id, mid=message.message_id)
    await message.answer(t(lang, "nw.preview"), reply_markup=confirm_kb(lang))


@router.message(Command("flight"))
async def cmd_flight(message: Message, state: FSMContext, session: AsyncSession, lang: str,
                     is_admin: bool, road_channel: str | None) -> None:
    if not is_admin:
        return
    await state.clear()
    if not await need_channel(message, session, lang, road_channel):
        return
    rows = [[btn(t(lang, f"fl.btn.{k}"), f"fl:{k}")] for k in FLIGHT]
    await message.answer(t(lang, "fl.ask"), reply_markup=kb(rows + [cancel_row(lang)]))


@router.callback_query(F.data.startswith("fl:"))
async def flight_status(cb: CallbackQuery, state: FSMContext, lang: str, channel_lang: str,
                        is_admin: bool) -> None:
    status = cb.data.split(":", 1)[1]
    if not is_admin or status not in FLIGHT:
        return await cb.answer()
    text = t(channel_lang, f"fl.post.{status}", date=local_now().strftime("%d.%m"))
    await state.set_state(NewsPost.confirm)
    await state.update_data(kind="text", text=text)
    await show(cb, t(lang, "nw.preview_text", text=text), confirm_kb(lang))


@router.callback_query(NewsPost.confirm, F.data == "nw:pub")
async def news_publish(cb: CallbackQuery, state: FSMContext, bot: Bot, session: AsyncSession, lang: str,
                       channel_lang: str, is_admin: bool, road_channel: str | None) -> None:
    if not is_admin:
        return await cb.answer()
    data = await state.get_data()
    await state.clear()
    channel = await channel_id(session, road_channel)
    if not channel:
        return await show(cb, t(lang, "adm.post_none"))
    markup = await open_app_kb(bot, channel_lang)
    try:
        if data.get("kind") == "copy":
            await bot.copy_message(channel, data["chat"], data["mid"], reply_markup=markup)
        elif data.get("kind") == "text":
            await bot.send_message(channel, data["text"], reply_markup=markup)
        else:
            return await show(cb, t(lang, "stale_button"))
    except TelegramAPIError:
        return await show(cb, t(lang, "adm.post_error"))
    await show(cb, t(lang, "nw.done"))


@router.callback_query(F.data == "nw:pub")
async def news_stale(cb: CallbackQuery, lang: str) -> None:
    await cb.answer(t(lang, "stale_button"), show_alert=True)


@router.message(Command("digest"))
async def cmd_digest(message: Message, command: CommandObject, bot: Bot, session: AsyncSession, lang: str,
                     channel_lang: str, is_admin: bool, road_channel: str | None) -> None:
    """/digest — опубликовать сводку объявлений сейчас; /digest on|off — каждый вечер или нет."""
    if not is_admin:
        return
    arg = (command.args or "").strip().lower()
    if arg in ("on", "off"):
        await set_setting(session, "digest", arg)
        return await message.answer(t(lang, f"dg.{arg}"))
    channel = await need_channel(message, session, lang, road_channel)
    if not channel:
        return
    result = await post_digest(bot, channel, channel_lang, session)
    state = t(lang, "dg.off" if await get_setting(session, "digest") == "off" else "dg.on")
    await message.answer(t(lang, f"dg.{result}") + "\n\n" + state)
