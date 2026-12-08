"""Проверка initData из Telegram Mini App.

Telegram подписывает данные о пользователе ключом бота. Подделать их без токена нельзя,
поэтому отдельной регистрации и паролей в приложении нет.
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

MAX_AGE = 24 * 3600  # старше суток — просим открыть приложение заново


def verify_signed(data: str, bot_token: str, now: float | None = None) -> dict[str, str] | None:
    """Проверить подписанную Telegram строку (initData или ответ requestContact).

    Возвращает поля без hash или None, если подпись неверна или данные старше суток.
    """
    if not data:
        return None
    try:
        pairs = dict(parse_qsl(data, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return None
    received = pairs.pop("hash", "")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, received):
        return None
    try:
        auth_date = int(pairs.get("auth_date", "0"))
    except ValueError:
        return None
    if (now or time.time()) - auth_date > MAX_AGE:
        return None
    return pairs


def _json_field(pairs: dict[str, str] | None, field: str) -> dict | None:
    if pairs is None:
        return None
    try:
        value = json.loads(pairs.get(field, ""))
    except ValueError:
        return None
    return value if isinstance(value, dict) and value.get("user_id" if field == "contact" else "id") else None


def check_init_data(init_data: str, bot_token: str, now: float | None = None) -> dict | None:
    """Данные пользователя Telegram из initData или None."""
    return _json_field(verify_signed(init_data, bot_token, now), "user")


def check_contact(response: str, bot_token: str, now: float | None = None) -> dict | None:
    """Контакт из WebApp.requestContact: {phone_number, user_id, ...} или None."""
    return _json_field(verify_signed(response, bot_token, now), "contact")


def sign_init_data(user: dict, bot_token: str, auth_date: int | None = None, field: str = "user") -> str:
    """Подписать данные так же, как Telegram. Нужна для тестов и локального просмотра."""
    from urllib.parse import urlencode
    pairs = {"auth_date": str(auth_date or int(time.time())),
             field: json.dumps(user, ensure_ascii=False, separators=(",", ":"))}
    if field == "user":
        pairs["query_id"] = "test"
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)
