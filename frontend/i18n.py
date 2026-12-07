"""A small translation layer: English text is the key, other languages are JSON files.

Templates use ``{% t "Find a doctor" %}`` and JavaScript uses ``CS.t("Find a doctor")``.
The visitor's language comes from the ``careslot_lang`` cookie. With no file for a
language (or no entry for a text) the English text is shown, so pages always work.
Bangla arrives on Day 11 as ``frontend/locale/bn.json``.
"""
import json
from functools import lru_cache
from pathlib import Path

LANGUAGES = {"en": "English", "bn": "বাংলা"}
DEFAULT_LANGUAGE = "en"
COOKIE_NAME = "careslot_lang"
LOCALE_DIR = Path(__file__).resolve().parent / "locale"


@lru_cache(maxsize=None)
def strings(lang: str) -> dict:
    path = LOCALE_DIR / f"{lang}.json"
    if lang == DEFAULT_LANGUAGE or not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def language_of(request) -> str:
    lang = request.COOKIES.get(COOKIE_NAME, DEFAULT_LANGUAGE) if request is not None else DEFAULT_LANGUAGE
    return lang if lang in LANGUAGES else DEFAULT_LANGUAGE


def translate(text: str, lang: str) -> str:
    return strings(lang).get(text, text)
