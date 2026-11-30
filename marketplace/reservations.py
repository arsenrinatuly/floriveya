from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import Order, OrderItem, Product


@transaction.atomic
def finish_order(orders, order_id, status):
    # Acquire the row before rechecking joined filters against current status.
    locked = Order.objects.select_for_update().filter(pk=order_id).only("pk").first()
    if locked is None:
        return 0
    changed = orders.filter(pk=order_id).update(status=status, cancelled_at=timezone.now())
    if changed:
        reserved = OrderItem.objects.filter(order_id=order_id, stock_reserved=True).order_by("product_id")
        for item in reserved:
            Product.objects.filter(pk=item.product_id, stock__isnull=False).update(stock=F("stock") + item.quantity)
    return changed


def orders_for_products(product_ids):
    items = OrderItem.objects.filter(product_id__in=product_ids).values("order_id")
    return Order.objects.filter(pk__in=items)


def expire_orders(orders=None, *, limit=20):
    if orders is None:
        orders = Order.objects.all()
    due = orders.filter(status=Order.Status.NEW, invoice_due_at__lte=timezone.now())
    identifiers = list(due.order_by("invoice_due_at").values_list("pk", flat=True)[:limit])
    return sum(finish_order(due, order_id, Order.Status.EXPIRED) for order_id in identifiers)
