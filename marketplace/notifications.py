from datetime import timedelta

from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .i18n import tr
from .models import NotificationState, Order
from .sandbox import seller_order_scope

BUYER_EVENTS = {
    "invoiced_at": "Магазин выставил счёт",
    "confirmed_at": "Магазин подтвердил оплату",
    "dispatched_at": "Заказ передан в доставку",
    "delivered_at": "Заказ вручён",
}
INVOICE_REMINDER = timedelta(minutes=30)


@require_http_methods(["GET", "POST"])
@never_cache
def notifications(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": tr("Войдите, чтобы продолжить.")}, status=401)
    now = timezone.now()
    states = NotificationState.objects.filter(user=request.user)
    if request.method == "POST":
        try:
            through = parse_datetime(request.POST.get("through", ""))
        except ValueError:
            through = None
        if not through or timezone.is_naive(through) or through > now:
            return JsonResponse({"error": tr("Не удалось отметить уведомления.")}, status=400)
        NotificationState.objects.get_or_create(user=request.user, defaults={"seen_at": through})
        states.filter(seen_at__lt=through).update(seen_at=through)
        return JsonResponse({"ok": True})

    since = now - timedelta(days=14)
    seen_at = states.values_list("seen_at", flat=True).first() or since
    events = []
    owned = Order.objects.filter(buyer=request.user)
    for field, label in BUYER_EVENTS.items():
        matching = owned.filter(**{field + "__range": (since, now)}).order_by("-" + field)
        events.extend((timestamp, ident, label, shop, False) for ident, timestamp, shop in
                      matching.values_list("pk", field, "shop__name")[:40])
    seller_orders = Order.objects.filter(seller_order_scope(request.user), created_at__range=(since, now))
    events.extend((timestamp, ident, "Новый заказ", shop, True) for ident, timestamp, shop in
                  seller_orders.values_list("pk", "created_at", "shop__name")[:40])
    due = seller_orders.filter(status=Order.Status.NEW, created_at__lte=now - INVOICE_REMINDER).filter(
        Q(invoice_due_at__isnull=True) | Q(invoice_due_at__gt=now),
    ).order_by("-created_at")
    events.extend((timestamp + INVOICE_REMINDER, ident, "Пора выставить счёт", shop, True) for ident, timestamp, shop in
                  due.values_list("pk", "created_at", "shop__name")[:40])
    events.sort(key=lambda event: event[0], reverse=True)
    return JsonResponse({
        "observedAt": now.isoformat(),
        "items": [
            {"at": timestamp.isoformat(), "order": str(ident), "label": tr(label), "shop": shop,
             "seller": seller, "unread": timestamp > seen_at}
            for timestamp, ident, label, shop, seller in events[:40]
        ],
    })
