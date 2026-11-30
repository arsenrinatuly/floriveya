from datetime import datetime, UTC
from ipaddress import IPv6Address, ip_address, ip_network
from secrets import randbelow
from time import time

from django.conf import settings
from django.db.models import F
from django.http import JsonResponse
from django.utils.crypto import salted_hmac

from .i18n import tr
from .models import AuthRateWindow


LIMITS = {
    "login": (900, 120, 8),
    "signup": (3600, 12, 5),
    "password": (900, 60, 8),
    "admin": (900, 60, 8),
}


def client_bucket(request):
    raw = request.META.get("REMOTE_ADDR", "")
    if settings.AUTH_TRUST_FORWARDED_FOR:
        value = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
        if value:
            raw = value
    try:
        address = ip_address(raw)
    except ValueError:
        return "unknown"
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        return str(ip_network(f"{address}/64", strict=False))
    return str(address)


def window_key(action, scope, expires, value):
    return salted_hmac("floriveya.auth", f"{action}:{scope}:{expires}:{value}", algorithm="sha256").hexdigest()


def clear_account_attempts(action, identity):
    duration = LIMITS[action][0]
    expires = (int(time()) // duration + 1) * duration
    AuthRateWindow.objects.filter(pk=window_key(action, "account", expires, identity)).update(attempts=0)


def throttle(request, action, identity):
    duration, client_limit, identity_limit = LIMITS[action]
    now = int(time())
    expires = (now // duration + 1) * duration
    expiry = datetime.fromtimestamp(expires, UTC)
    for scope, value, limit in (
        ("client", client_bucket(request), client_limit),
        ("account", identity, identity_limit),
    ):
        if not value:
            continue
        key = window_key(action, scope, expires, value)
        bucket, _ = AuthRateWindow.objects.get_or_create(pk=key, defaults={"expires_at": expiry})
        if not AuthRateWindow.objects.filter(pk=bucket.pk, attempts__lt=limit).update(attempts=F("attempts") + 1):
            return expires - now
    if randbelow(16) == 0:
        stale = AuthRateWindow.objects.filter(expires_at__lte=datetime.fromtimestamp(now, UTC)).order_by("expires_at")
        AuthRateWindow.objects.filter(pk__in=list(stale.values_list("pk", flat=True)[:128])).delete()
    return None


def retry_later(seconds):
    minutes = (seconds + 59) // 60
    return JsonResponse(
        {"error": tr("Слишком много попыток. Повторите через {minutes} мин.").format(minutes=minutes)},
        status=429,
        headers={"Retry-After": str(seconds)},
    )
