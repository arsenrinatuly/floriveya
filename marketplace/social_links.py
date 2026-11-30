import re
from urllib.parse import urlsplit

SOCIAL_PROFILES = {
    "instagram": ("instagram.com", re.compile(r"/[A-Za-z0-9._]{1,30}/?")),
    "tiktok": ("tiktok.com", re.compile(r"/@[A-Za-z0-9._]{1,24}/?")),
    "telegram": ("t.me", re.compile(r"/[A-Za-z0-9_]{5,32}/?")),
    "whatsapp": ("wa.me", re.compile(r"/[1-9][0-9]{7,14}/?")),
}
INSTAGRAM_RESERVED_PATHS = {"accounts", "about", "direct", "explore", "p", "reel", "reels", "stories"}


def normalize_social_links(links):
    if not isinstance(links, dict) or links.keys() - SOCIAL_PROFILES.keys():
        raise ValueError("Unknown social network")
    normalized = {}
    for key, value in links.items():
        if not isinstance(value, str) or len(value) > 300:
            raise ValueError(key)
        value = value.strip()
        if not value:
            continue
        if any(character.isspace() or ord(character) < 32 for character in value):
            raise ValueError(key)
        domain, path_pattern = SOCIAL_PROFILES[key]
        url = urlsplit(value)
        if url.scheme != "https" or url.netloc.lower() not in {domain, "www." + domain} or not path_pattern.fullmatch(url.path):
            raise ValueError(key)
        path = url.path.rstrip("/")
        if key == "instagram" and path[1:].lower() in INSTAGRAM_RESERVED_PATHS:
            raise ValueError(key)
        normalized[key] = "https://" + domain + path
    return normalized


def public_social_links(stored):
    if not isinstance(stored, dict):
        return {}
    valid = {}
    for key in SOCIAL_PROFILES.keys() & stored.keys():
        try:
            valid.update(normalize_social_links({key: stored[key]}))
        except ValueError:
            continue
    return valid
