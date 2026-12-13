"""Сценарии целиком: апдейты Telegram идут через настоящий Dispatcher,
а запросы к API Telegram перехватываются фейковой сессией."""

import itertools
from datetime import datetime

import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import (
    EditMessageText, GetMe, SendDocument, SendMessage, SendPhoto, TelegramMethod,
)
from aiogram.types import CallbackQuery, Chat, Contact, Message, PhotoSize, Update, User as TgUser

from pamirgo.bot import make_bot, make_dispatcher
from pamirgo.models import Trip

ADMIN = 999
DRIVER = 100
PASSENGER = 200


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls: list[TelegramMethod] = []
        self.ids = itertools.count(1000)

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, GetMe):
            return TgUser(id=1, is_bot=True, first_name="bot", username="PamirGoo_bot")
        if isinstance(method, (SendMessage, EditMessageText, SendPhoto, SendDocument)):
            return Message(message_id=next(self.ids), date=datetime.now(),
                           chat=Chat(id=method.chat_id if isinstance(method.chat_id, int) else -100, type="private"),
                           text=getattr(method, "text", None))
        return True

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""


class Harness:
    def __init__(self, sessionmaker, road_channel=None):
        self.fake = FakeSession()
        self.bot: Bot = make_bot("1:TEST", session=self.fake)
        self.dp = make_dispatcher(sessionmaker, frozenset({ADMIN}), road_channel=road_channel)
        self.update_ids = itertools.count(1)
        self.sessionmaker = sessionmaker

    def tg_user(self, uid):
        return TgUser(id=uid, is_bot=False, first_name=f"U{uid}", username=f"u{uid}")

    async def feed(self, **kw):
        raw = Update(update_id=next(self.update_ids), **kw).model_dump(exclude_none=True)
        update = Update.model_validate(raw, context={"bot": self.bot})
        await self.dp.feed_update(self.bot, update)

    async def send(self, uid, text=None, **extra):
        self.fake.calls.clear()
        msg = Message(message_id=next(self.fake.ids), date=datetime.now(),
                      chat=Chat(id=uid, type="private"), from_user=self.tg_user(uid),
                      text=text, **extra)
        await self.feed(message=msg)
        return self.outgoing()

    async def press(self, uid, data):
        self.fake.calls.clear()
        msg = Message(message_id=next(self.fake.ids), date=datetime.now(),
                      chat=Chat(id=uid, type="private"), text="...")
        cb = CallbackQuery(id=str(next(self.fake.ids)), from_user=self.tg_user(uid),
                           chat_instance="ci", data=data, message=msg)
        await self.feed(callback_query=cb)
        return self.outgoing()

    def outgoing(self):
        return [c for c in self.fake.calls if isinstance(c, (SendMessage, EditMessageText, SendPhoto))]

    def to_chat(self, chat_id):
        return [c for c in self.outgoing() if c.chat_id == chat_id]

    @staticmethod
    def buttons(call):
        markup = call.reply_markup
        if markup is None or not hasattr(markup, "inline_keyboard"):
            return []
        return [b.callback_data for row in markup.inline_keyboard for b in row]


async def enable_sections(sessionmaker):
    """Старые сценарии бота (поездки, посылки, тракт) — с включёнными разделами, как после /features."""
    from pamirgo.board import set_feature
    async with sessionmaker() as s, s.begin():
        await set_feature(s, "rides", True)
        await set_feature(s, "parcels", True)


@pytest_asyncio.fixture(params=[None])
async def h(sessionmaker, request):
    await enable_sections(sessionmaker)
    harness = Harness(sessionmaker, request.param)
    yield harness
    # роутеры модулей — синглтоны; отцепляем их, чтобы следующий тест собрал Dispatcher заново
    for router in harness.dp.sub_routers:
        router._parent_router = None


async def start(h, uid, lang="ru"):
    out = await h.send(uid, "/start")
    assert f"lang:{lang}" in h.buttons(out[-1])
    out = await h.press(uid, f"lang:{lang}")
    return out


async def create_trip(h):
    await start(h, DRIVER)
    out = await h.send(DRIVER, "🚗 Создать поездку")
    assert out[-1].text == "Откуда едете?"
    await h.press(DRIVER, "tc:f:dushanbe")
    await h.press(DRIVER, "tc:t:khorog")
    await h.press(DRIVER, "tc:d:1")
    await h.press(DRIVER, "tc:h:05:00")
    out = await h.send(DRIVER, "Prado, белый")
    assert "tc:s:3" in h.buttons(out[-1])
    await h.press(DRIVER, "tc:s:3")
    await h.send(DRIVER, "450")
    out = await h.press(DRIVER, "tc:p:1")
    assert "номер" in out[-1].text
    out = await h.send(DRIVER, contact=Contact(phone_number="992931234567", first_name="D",
                                               user_id=DRIVER))
    assert "Prado" in out[-1].text and "tc:pub" in h.buttons(out[-1])
    out = await h.press(DRIVER, "tc:pub")
    assert "опубликована" in out[-1].text
    async with h.sessionmaker() as s:
        trip = (await s.execute(Trip.__table__.select())).first()
    return trip.id


async def test_start_asks_language_then_menu(h):
    out = await start(h, PASSENGER, "tg")
    assert any("Ба куҷо меравем" in (c.text or "") for c in out)
    # повторный /start сразу показывает меню
    out = await h.send(PASSENGER, "/start")
    assert "Ба куҷо меравем" in out[-1].text


async def register_user(h, uid, first="Саид", last="Мамадбеков"):
    """Регистрация, как в приложении: подтверждённый номер + имя и фамилия."""
    from pamirgo.models import User
    from pamirgo.services import register, save_identity, verify_phone
    async with h.sessionmaker() as s, s.begin():
        await verify_phone(s, await s.get(User, uid), f"+99290000{uid:04d}")
        await save_identity(s, uid, first, last)
        await register(s, uid, "passenger")


async def test_unregistered_cannot_book_in_bot(h):
    trip_id = await create_trip(h)
    await start(h, PASSENGER)
    out = await h.press(PASSENGER, f"bks:{trip_id}:1")
    assert "регистрац" in out[-1].text.lower()
    assert not [c for c in out if c.chat_id == DRIVER]


async def test_trip_search_book_confirm(h):
    trip_id = await create_trip(h)
    await start(h, PASSENGER)
    await register_user(h, PASSENGER)

    await h.send(PASSENGER, "🔍 Найти поездку")
    await h.press(PASSENGER, "fs:f:dushanbe")
    await h.press(PASSENGER, "fs:t:khorog")
    out = await h.press(PASSENGER, "fs:w:1")
    assert f"tr:{trip_id}" in h.buttons(out[-1])

    out = await h.press(PASSENGER, f"tr:{trip_id}")
    assert "+992" not in out[-1].text  # телефон скрыт до подтверждения
    await h.press(PASSENGER, f"bk:{trip_id}")
    out = await h.press(PASSENGER, f"bks:{trip_id}:2")
    to_driver = [c for c in out if c.chat_id == DRIVER]
    assert to_driver and "Новая бронь" in to_driver[0].text
    accept = [d for d in h.buttons(to_driver[0]) if d.startswith("bka:")][0]

    out = await h.press(DRIVER, accept)
    to_passenger = [c for c in out if c.chat_id == PASSENGER]
    assert "+992931234567" in to_passenger[0].text
    assert "Осталось мест: 1" in out[-1].text
    assert "Саид М." in to_driver[0].text and "Новый" in to_driver[0].text  # имя без фамилии + рейтинг

    # кнопки под напоминанием: «Еду» ничего не меняет, «Отменить» — отменяет и сообщает водителю
    bid = accept.split(":")[1]
    out = await h.press(PASSENGER, f"rm:ok:{bid}")
    assert not [c for c in out if getattr(c, "chat_id", None) == DRIVER]
    out = await h.press(DRIVER, f"rm:no:{bid}")      # чужая бронь
    assert not [c for c in out if getattr(c, "chat_id", None) == PASSENGER]

    # пассажир отменяет — водитель получает уведомление
    await h.press(PASSENGER, "my:b")
    booking_btn = h.buttons((await h.press(PASSENGER, "my:b"))[-1])[0]
    await h.press(PASSENGER, booking_btn)
    out = await h.press(PASSENGER, "mybc:" + booking_btn.split(":")[1])
    assert any(c.chat_id == DRIVER and "отменил" in c.text for c in out)


async def test_home_dashboard_and_road_map(h):
    trip_id = await create_trip(h)
    await start(h, PASSENGER)
    await h.press(PASSENGER, "rd:new")
    await h.press(PASSENGER, "rn:s:kalaikhumb_rushan")
    await h.press(PASSENGER, "rn:st:closed")
    await h.press(PASSENGER, "rn:skip")
    out = await h.send(PASSENGER, "Сель у Хостава")
    road = out[-1].text
    assert "🏙 <b>Душанбе</b>" in road and "🏔 <b>Хорог</b>" in road
    assert "┃ 🔴 закрыто" in road and "Сель у Хостава" in road
    assert "❔" in road  # другие участки без данных

    out = await h.send(PASSENGER, "/start")
    home = out[-1].text
    assert "Поездок на неделю: <b>1</b>" in home
    assert "🔴 1" in home and "Закрыто: Калаи-Хумб – Рушан" in home

    out = await h.press(PASSENGER, f"tr:{trip_id}")
    assert "Душанбе ━━▶ Хорог" in out[-1].text and "~14 ч" in out[-1].text
    assert "🆕 новый водитель" in out[-1].text and "3 места" in out[-1].text


async def test_menu_button_interrupts_form(h):
    await start(h, DRIVER)
    await h.send(DRIVER, "🚗 Создать поездку")
    await h.press(DRIVER, "tc:f:dushanbe")
    await h.press(DRIVER, "tc:t:khorog")
    await h.press(DRIVER, "tc:d:1")
    await h.press(DRIVER, "tc:h:05:00")
    # вместо названия машины нажали кнопку меню
    out = await h.send(DRIVER, "🛣 Статус дороги")
    assert "Памирский тракт" in out[-1].text


async def test_road_report_flow(h):
    await start(h, PASSENGER)
    out = await h.send(PASSENGER, "🛣 Статус дороги")
    assert "❔" in out[-1].text
    await h.press(PASSENGER, "rd:new")
    await h.press(PASSENGER, "rn:s:rushan_khorog")
    await h.press(PASSENGER, "rn:st:closed")
    out = await h.send(PASSENGER, photo=[
        PhotoSize(file_id="small", file_unique_id="a", width=320, height=240),
        PhotoSize(file_id="mid", file_unique_id="b", width=800, height=600),
        PhotoSize(file_id="big", file_unique_id="c", width=1280, height=960),
    ])
    assert "200" in out[-1].text  # просит комментарий
    out = await h.send(PASSENGER, "Обвал у Барсема")
    assert "Спасибо" in out[-1].text and "🔴" in out[-1].text

    out = await h.press(PASSENGER, "rd:s:rushan_khorog")
    assert "Обвал у Барсема" in out[-1].text
    photo_btn = [b for b in h.buttons(out[-1]) if b.startswith("rd:ph:")][0]
    out = await h.press(PASSENGER, photo_btn)
    assert isinstance(out[-1], SendPhoto) and out[-1].photo == "mid"

    # второй отчёт сразу — антиспам
    await h.press(PASSENGER, "rn:s:rushan_khorog")
    await h.press(PASSENGER, "rn:st:open")
    await h.press(PASSENGER, "rn:skip")
    out = await h.press(PASSENGER, "rn:skip")
    assert "30" in out[-1].text


async def test_parcel_flow(h):
    await start(h, PASSENGER)
    await start(h, DRIVER)
    await h.send(PASSENGER, "📦 Посылки")
    await h.press(PASSENGER, "pc:send")
    await h.press(PASSENGER, "ps:f:dushanbe")
    await h.press(PASSENGER, "ps:t:khorog")
    await h.press(PASSENGER, "ps:u:3")
    await h.send(PASSENGER, "Лекарства для мамы")
    out = await h.press(PASSENGER, "ps:z:s")
    assert "опубликовано" in out[-1].text

    await h.press(DRIVER, "pc:browse")
    await h.press(DRIVER, "pb:f:dushanbe")
    out = await h.press(DRIVER, "pb:t:khorog")
    parcel_btn = h.buttons(out[-1])[0]
    await h.press(DRIVER, parcel_btn)
    out = await h.press(DRIVER, "pct:" + parcel_btn.split(":")[1])
    to_sender = [c for c in out if c.chat_id == PASSENGER][0]
    agree = [b for b in h.buttons(to_sender) if b.endswith(":1")][0]
    out = await h.press(PASSENGER, agree)
    assert any(c.chat_id == DRIVER and "согласен" in c.text for c in out)


async def test_complaint_reaches_admin_and_ban_blocks(h):
    trip_id = await create_trip(h)
    await start(h, PASSENGER)
    await start(h, ADMIN)
    await h.press(PASSENGER, f"cm:trip:{trip_id}")
    out = await h.press(PASSENGER, f"cmr:trip:{trip_id}:fraud")
    to_admin = [c for c in out if c.chat_id == ADMIN]
    assert to_admin and "Жалоба" in to_admin[0].text
    ban = [b for b in h.buttons(to_admin[0]) if b.endswith(":ban")][0]

    out = await h.press(PASSENGER, ban)  # не админ — ничего не происходит
    assert out == []
    out = await h.press(ADMIN, ban)
    assert "закрыта" in out[-1].text

    out = await h.send(DRIVER, "/start")
    assert "Доступ ограничен" in out[-1].text

    out = await h.send(ADMIN, "/stats")
    assert "Пользователей: 3" in out[-1].text


CHANNEL = "@pamirgo_road"


async def report(h, uid, seg, status, photo=False, comment=None):
    await h.press(uid, f"rn:s:{seg}")
    await h.press(uid, f"rn:st:{status}")
    if photo:
        await h.send(uid, photo=[PhotoSize(file_id="mid", file_unique_id="b", width=800, height=600)])
    else:
        await h.press(uid, "rn:skip")
    if comment:
        return await h.send(uid, comment)
    return await h.press(uid, "rn:skip")


@pytest.mark.parametrize("h", [CHANNEL], indirect=True)
async def test_channel_posts_only_on_change(h):
    await start(h, PASSENGER)
    await start(h, DRIVER)
    await start(h, ADMIN)

    await report(h, PASSENGER, "kalaikhumb_rushan", "closed", comment="Сель у Хостава")
    posts = h.to_chat(CHANNEL)
    assert len(posts) == 1
    assert "🔴 <b>Калаи-Хумб – Рушан</b>: закрыто" in posts[0].text and "Сель у Хостава" in posts[0].text
    url = posts[0].reply_markup.inline_keyboard[0][0].url
    assert url == "https://t.me/PamirGoo_bot?start=road"

    # другой человек подтверждает то же самое — в канал не дублируем
    await report(h, DRIVER, "kalaikhumb_rushan", "closed")
    assert h.to_chat(CHANNEL) == []

    # дорогу открыли, есть фото — пост с фото
    await report(h, ADMIN, "kalaikhumb_rushan", "open", photo=True, comment="Расчистили")
    posts = h.to_chat(CHANNEL)
    assert len(posts) == 1 and isinstance(posts[0], SendPhoto) and posts[0].photo == "mid"
    assert "🟢" in posts[0].caption

    # ссылка из канала открывает карту тракта
    out = await h.send(PASSENGER, "/start road")
    assert "Памирский тракт" in out[-1].text

    # сводка по команде админа
    out = await h.send(ADMIN, "/post")
    posts = h.to_chat(CHANNEL)
    assert posts and "Тракт на утро" in posts[0].text and "🟢 открыто" in posts[0].text
    assert "опубликована" in out[-1].text
    assert await h.send(PASSENGER, "/post") == []


async def test_no_channel_configured(h):
    await start(h, ADMIN)
    await report(h, ADMIN, "rushan_khorog", "closed")
    assert all(isinstance(c.chat_id, int) for c in h.outgoing())
    out = await h.send(ADMIN, "/post")
    assert "/channel" in out[-1].text


async def test_summary_skipped_without_fresh_reports(h):
    from pamirgo.channel import post_summary
    async with h.sessionmaker() as s:
        assert await post_summary(h.bot, CHANNEL, "tg", s) == "empty"
    assert h.fake.calls == []


async def test_bot_contact_verifies_phone(h):
    from pamirgo.models import Account
    await start(h, PASSENGER)
    out = await h.send(PASSENGER, contact=Contact(phone_number="992931112233", first_name="P", user_id=999))
    assert "собственный" in out[-1].text
    out = await h.send(PASSENGER, contact=Contact(phone_number="992931112233", first_name="P", user_id=PASSENGER))
    assert "подтверждён" in out[-1].text
    async with h.sessionmaker() as s:
        assert (await s.get(Account, PASSENGER)).phone_verified
