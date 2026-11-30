import json
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from django.utils.cache import patch_vary_headers

LANGUAGES = ("ru", "kk", "en")
SITE_LANGUAGE = ContextVar("site_language", default="ru")
COOKIE = "floriveya_language"


@lru_cache
def dictionary():
    return json.loads((Path(__file__).resolve().parent / "ui_translations.json").read_text(encoding="utf-8"))


def tr(message):
    language = SITE_LANGUAGE.get()
    return dictionary().get(language, {}).get(message, message) if language != "ru" else message


CITY_NAMES_EN = {
    "Астана": "Astana", "Алматы": "Almaty", "Шымкент": "Shymkent",
    "Караганда": "Karaganda", "Актобе": "Aktobe", "Павлодар": "Pavlodar",
    "Семей": "Semey", "Усть-Каменогорск": "Oskemen", "Костанай": "Kostanay",
    "Кызылорда": "Kyzylorda", "Тараз": "Taraz", "Актау": "Aktau",
    "Атырау": "Atyrau", "Уральск": "Oral", "Кокшетау": "Kokshetau",
    "Петропавловск": "Petropavl", "Талдыкорган": "Taldykorgan",
}
CYRILLIC = "абвгдеёжзийклмнопрстуфхцчшщъыьэюяәғқңөұүіһ"
LATIN = tuple("a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya a gh q ng o u u i h".split())
TRANSLITERATION = str.maketrans({
    **{key: val.replace("_", "") for key, val in zip(CYRILLIC, LATIN)},
    **{key.upper(): val.replace("_", "").capitalize() for key, val in zip(CYRILLIC, LATIN)},
})


def english_city_name(name, name_kk=""):
    return CITY_NAMES_EN.get(name, (name_kk or name).translate(TRANSLITERATION))


def city_label(name, name_kk=""):
    language = SITE_LANGUAGE.get()
    if language == "kk":
        return name_kk or name
    if language == "en":
        return english_city_name(name, name_kk)
    return name



def locale_context(request):
    return {
        "site_language": SITE_LANGUAGE.get(),
        "brand_name": tr("Флоривея"),
        "home_title": tr("Флоривея — цветы, которые говорят"),
        "home_description": tr("Цветы и подарки от локальных флористов Казахстана."),
        "noscript_text": tr("Для работы витрины включите JavaScript."),
        "language_links": [
        (code, label, language_url(request, code))
        for code, label in (("ru", "Русский"), ("kk", "Қазақша"), ("en", "English"))
    ]}


def language_url(request, language):
    query = request.GET.copy()
    query["lang"] = language
    return f"{request.path}?{query.urlencode()}"


class SiteLanguageMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(("/static/", "/media/", "/admin/")):
            return self.get_response(request)
        selected = request.GET.get("lang")
        saved = request.COOKIES.get(COOKIE)
        language = selected if selected in LANGUAGES else saved if saved in LANGUAGES else "ru"
        token = SITE_LANGUAGE.set(language)
        try:
            response = self.get_response(request)
            response.headers["Content-Language"] = language
            patch_vary_headers(response, ["Cookie"])
            if selected in LANGUAGES and selected != saved and request.method in ("GET", "HEAD"):
                response.set_cookie(COOKIE, selected, max_age=31536000, samesite="Lax", secure=request.is_secure())
            return response
        finally:
            SITE_LANGUAGE.reset(token)
