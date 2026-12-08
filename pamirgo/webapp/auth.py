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


def check_init_data(init_data: str, bot_token: str, now: float | None = None) -> dict | None:
    """Возвращает данные пользователя Telegram или None, если подпись неверна или устарела."""
    if not init_data:
        return None
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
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
        user = json.loads(pairs.get("user", ""))
    except ValueError:
        return None
    if (now or time.time()) - auth_date > MAX_AGE or not isinstance(user, dict) or "id" not in user:
        return None
    return user


def sign_init_data(user: dict, bot_token: str, auth_date: int | None = None) -> str:
    """Подписать initData так же, как Telegram. Нужна для тестов и локального просмотра."""
    from urllib.parse import urlencode
    pairs = {"auth_date": str(auth_date or int(time.time())), "query_id": "test",
             "user": json.dumps(user, ensure_ascii=False, separators=(",", ":"))}
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)
