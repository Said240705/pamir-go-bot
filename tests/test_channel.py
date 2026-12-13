"""Канал с телефона: подключение пересылкой поста, /news с предпросмотром, /flight, сводка объявлений,
ссылки из канала в приложение."""

from datetime import datetime, timedelta

import pytest
from aiogram.methods import CopyMessage, GetChat, GetChatMember, SendMessage
from aiogram.types import (
    Chat, ChatFullInfo, ChatMemberAdministrator, ChatMemberMember, MessageId, MessageOriginChannel,
    User as TgUser,
)

from pamirgo.board import create_listing, get_setting
from pamirgo.bot import make_bot
from pamirgo.channel import digest_text
from pamirgo.links import set_app_url
from pamirgo.timeutil import local_now
from tests.test_board import ad, person
from tests.test_flows import ADMIN, PASSENGER, FakeSession, Harness, start

CHANNEL_ID = -1001234567890


class ChannelFake(FakeSession):
    """Как FakeSession, плюс канал, где бот — админ (или нет, если can_post=False)."""

    def __init__(self):
        super().__init__()
        self.can_post = True

    async def make_request(self, bot, method, timeout=None):
        if isinstance(method, GetChat):
            if method.chat_id not in (CHANNEL_ID, "@pamirgo_news"):
                from aiogram.exceptions import TelegramBadRequest
                raise TelegramBadRequest(method, "chat not found")
            self.calls.append(method)
            return ChatFullInfo.model_construct(id=CHANNEL_ID, type="channel", title="Pamir Go News")
        if isinstance(method, GetChatMember):
            self.calls.append(method)
            me = TgUser(id=1, is_bot=True, first_name="bot")
            if not self.can_post:
                return ChatMemberMember(user=me)
            return ChatMemberAdministrator.model_construct(user=me, status="administrator", can_post_messages=True)
        if isinstance(method, CopyMessage):
            self.calls.append(method)
            return MessageId(message_id=next(self.ids))
        return await super().make_request(bot, method, timeout)


@pytest.fixture
def ch(sessionmaker):
    harness = Harness(sessionmaker)
    harness.fake = ChannelFake()
    harness.bot = make_bot("1:TEST", session=harness.fake)
    set_app_url("https://pamirgo.example")
    yield harness
    set_app_url(None)
    for router in harness.dp.sub_routers:
        router._parent_router = None


def sent(h, cls=SendMessage):
    return [c for c in h.fake.calls if isinstance(c, cls)]


async def test_connect_channel_by_forward_and_publish(ch):
    await start(ch, ADMIN)
    await start(ch, PASSENGER)
    # обычному пользователю команды канала ничего не делают
    assert await ch.send(PASSENGER, "/channel") == [] and await ch.send(PASSENGER, "/news") == []

    out = await ch.send(ADMIN, "/news")
    assert "не подключён" in out[-1].text

    out = await ch.send(ADMIN, "/channel")
    assert "Перешлите" in out[-1].text and "не подключён" in out[-1].text
    out = await ch.send(ADMIN, "просто текст")
    assert "именно из канала" in out[-1].text
    origin = MessageOriginChannel(date=datetime.now(), chat=Chat(id=CHANNEL_ID, type="channel"), message_id=7)
    out = await ch.send(ADMIN, "пост из канала", forward_origin=origin)
    assert "✅ Канал «Pamir Go News» подключён" in out[-1].text
    async with ch.sessionmaker() as s:
        assert await get_setting(s, "channel") == str(CHANNEL_ID)

    # пост: предпросмотр у админа, в канал — только после «Опубликовать»
    await ch.send(ADMIN, "/news")
    ch.fake.calls.clear()
    out = await ch.send(ADMIN, "Завтра на Хорог идёт 5 машин")
    copies = sent(ch, CopyMessage)
    assert len(copies) == 1 and copies[0].chat_id == ADMIN
    assert copies[0].reply_markup.inline_keyboard[0][0].url == "https://t.me/PamirGoo_bot?start=app"
    assert "nw:pub" in Harness.buttons(out[-1])
    await ch.press(ADMIN, "nw:pub")
    copies = sent(ch, CopyMessage)
    assert len(copies) == 1 and copies[0].chat_id == str(CHANNEL_ID) and copies[0].from_chat_id == ADMIN
    # повторное нажатие не публикует второй раз
    ch.fake.calls.clear()
    await ch.press(ADMIN, "nw:pub")
    assert sent(ch, CopyMessage) == []


async def test_connect_errors_and_flight(ch):
    await start(ch, ADMIN)
    out = await ch.send(ADMIN, "/channel @nope")
    assert "Не нашёл канал" in out[-1].text
    ch.fake.can_post = False
    out = await ch.send(ADMIN, "/channel @pamirgo_news")
    assert "не может публиковать" in out[-1].text
    ch.fake.can_post = True
    out = await ch.send(ADMIN, "/channel pamirgo_news")
    assert "подключён" in out[-1].text

    out = await ch.send(ADMIN, "/flight")
    assert Harness.buttons(out[-1])[:3] == ["fl:ok", "fl:late", "fl:no"]
    out = await ch.press(ADMIN, "fl:no")
    assert "не летит" in out[-1].text and "nw:pub" in Harness.buttons(out[-1])
    assert ch.to_chat(str(CHANNEL_ID)) == []
    await ch.press(ADMIN, "nw:pub")
    posts = ch.to_chat(str(CHANNEL_ID))
    assert len(posts) == 1 and "Рейс Душанбе — Хорог" in posts[0].text and "Pamir Go" in posts[0].text
    assert await ch.press(PASSENGER, "fl:ok") == []


async def test_digest(ch):
    now = local_now()
    async with ch.sessionmaker() as s, s.begin():
        assert await digest_text(s, "ru", now) is None       # пусто — не публикуем
        seller = await person(s, 300)
        await create_listing(s, seller, ad(title="Сдаю <комнату>"), now - timedelta(hours=3))
        await create_listing(s, seller, ad(category="sell", title="Старое", price=""), now - timedelta(days=2))
    async with ch.sessionmaker() as s:
        text = await digest_text(s, "ru", now)
    assert "Новые объявления за день: 1" in text and "🏠 Сдаю &lt;комнату&gt; · Душанбе · 1200 смн" in text
    assert "Старое" not in text

    await start(ch, ADMIN)
    await ch.send(ADMIN, "/channel @pamirgo_news")
    out = await ch.send(ADMIN, "/digest")
    posts = ch.to_chat(str(CHANNEL_ID))
    assert len(posts) == 1 and posts[0].reply_markup.inline_keyboard[0][0].url.endswith("?start=board")
    assert "опубликована" in out[-1].text and "19:00" in out[-1].text
    out = await ch.send(ADMIN, "/digest off")
    assert "выключена" in out[-1].text
    async with ch.sessionmaker() as s:
        assert await get_setting(s, "digest") == "off"


async def test_links_from_channel_open_app(ch):
    await start(ch, PASSENGER)
    out = await ch.send(PASSENGER, "/start board")
    button = out[-1].reply_markup.inline_keyboard[0][0]
    assert button.web_app.url == "https://pamirgo.example/?screen=board"
    out = await ch.send(PASSENGER, "/start l_42")
    assert out[-1].reply_markup.inline_keyboard[0][0].web_app.url == "https://pamirgo.example/?listing=42"
    out = await ch.send(PASSENGER, "/start app")
    assert out[-1].reply_markup.inline_keyboard[0][0].web_app.url == "https://pamirgo.example/"
    out = await ch.send(PASSENGER, "/start l_abc")      # мусор — обычное приветствие с кнопкой приложения
    assert "объявления" in out[-1].text and out[-1].reply_markup.inline_keyboard[0][0].web_app
