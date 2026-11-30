import csv
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from marketplace.models import City


DIRECTORY = Path(__file__).resolve().parents[2] / "cities_kz.csv"


class Command(BaseCommand):
    help = "Загружает города Казахстана из классификатора КАТО."

    @transaction.atomic
    def handle(self, *args, **options):
        with DIRECTORY.open(encoding="utf-8", newline="") as source:
            entries = list(csv.DictReader(source))
        existing = list(City.objects.all())
        by_code = {city.kato_code: city for city in existing if city.kato_code}
        by_name = {city.name: city for city in existing}

        added, changed = [], []
        for entry in entries:
            city = by_code.get(entry["kato_code"]) or by_name.get(entry["name"])
            if city is None:
                added.append(City(**entry))
            elif any(getattr(city, field) != value for field, value in entry.items()):
                for field, value in entry.items():
                    setattr(city, field, value)
                changed.append(city)
        City.objects.bulk_create(added, ignore_conflicts=True)
        City.objects.bulk_update(changed, ["kato_code", "name", "name_kk", "region"])
        self.stdout.write(self.style.SUCCESS(f"Города: добавлено {len(added)}, обновлено {len(changed)}."))
