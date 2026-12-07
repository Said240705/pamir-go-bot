"""Переводы интерфейса.

Чтобы добавить язык (например, шугнанский), создайте файл i18n/<код>.py
со словарём TEXTS (те же ключи, что в ru.py) и добавьте его в LANGUAGES.
Если какого-то ключа нет, используется русский текст.
"""

from . import ru, tg

DEFAULT_LANG = "ru"
LANGUAGES: dict[str, dict[str, str]] = {
    "ru": ru.TEXTS,
    "tg": tg.TEXTS,
}


def t(lang: str | None, key: str, **kwargs) -> str:
    texts = LANGUAGES.get(lang or DEFAULT_LANG, LANGUAGES[DEFAULT_LANG])
    template = texts.get(key) or LANGUAGES[DEFAULT_LANG].get(key) or key
    return template.format(**kwargs) if kwargs else template


def all_variants(key: str) -> set[str]:
    """Текст кнопки на всех языках — чтобы ловить нажатия меню."""
    return {texts[key] for texts in LANGUAGES.values() if key in texts}
