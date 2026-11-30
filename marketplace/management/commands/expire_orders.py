from django.core.management.base import BaseCommand

from marketplace.reservations import expire_orders


class Command(BaseCommand):
    help = "Освобождает резервы по заказам с истёкшим сроком ожидания счёта."

    def handle(self, *args, **options):
        count = 0
        while expired := expire_orders(limit=100):
            count += expired
        self.stdout.write(f"Просроченных заказов закрыто: {count}.")
