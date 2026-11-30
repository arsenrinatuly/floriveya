from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

WINDOWS = ("10:00-13:00", "13:00-16:00", "16:00-19:00", "19:00-21:00")


def available_slots(shop, now=None, *, days=None, start_day=0):
    now = timezone.localtime(now or timezone.now())
    for offset in range(start_day, settings.BOOKING_DAYS if days is None else start_day + days):
        date = now.date() + timedelta(days=offset)
        if date.weekday() not in shop.delivery_days:
            continue
        for window in WINDOWS:
            if window not in shop.delivery_windows:
                continue
            start, end = window.split("-")
            starts_at = datetime.fromisoformat(f"{date}T{start}").replace(tzinfo=now.tzinfo)
            if starts_at <= now:
                continue
            yield {
                "id": f"{date}:{window}", "date": date.isoformat(), "start": start, "end": end,
                "day": offset, "startsAt": starts_at.isoformat(),
            }
