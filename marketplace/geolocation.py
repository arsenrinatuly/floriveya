from unicodedata import normalize
from urllib.parse import unquote

from django.conf import settings

from .i18n import TRANSLITERATION, english_city_name


# Some IP databases still use older names or a different Latin spelling.
CITY_ALIASES = {
    "Астана": ("Nur-Sultan", "Нур-Султан", "Aqmola"),
    "Алматы": ("Alma-Ata", "Алма-Ата"),
    "Шымкент": ("Chimkent", "Shymkent"),
    "Караганда": ("Qaraghandy", "Karagandy"),
    "Актобе": ("Aqtobe", "Aktyubinsk"),
    "Усть-Каменогорск": ("Ust-Kamenogorsk", "Öskemen"),
    "Уральск": ("Uralsk",),
    "Семей": ("Semipalatinsk",),
    "Тараз": ("Dzhambul",),
    "Кокшетау": ("Kokshetau",),
    "Петропавловск": ("Petropavlovsk",),
    "Талдыкорган": ("Taldy-Kurgan",),
    "Конаев": ("Qonaev", "Konaev", "Kapchagay"),
}


def city_key(value):
    return "".join(char for char in normalize("NFKD", value.casefold()) if char.isalnum())


def detect_city(request, cities):
    if not settings.GEOLOCATION_FROM_VERCEL or request.headers.get("X-Vercel-IP-Country") != "KZ":
        return None
    raw = request.headers.get("X-Vercel-IP-City", "")
    if not raw or len(raw) > 1000:
        return None
    target = city_key(unquote(raw))
    if not target:
        return None
    matches = []
    for city in cities:
        russian, kazakh = city["name"], city["name_kk"]
        names = (
            russian, kazakh, english_city_name(russian, kazakh),
            russian.translate(TRANSLITERATION), *CITY_ALIASES.get(russian, ()),
        )
        if any(city_key(name) == target for name in names):
            matches.append(city["id"])
    return matches[0] if len(matches) == 1 else None
