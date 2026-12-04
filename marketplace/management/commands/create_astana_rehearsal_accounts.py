import json
import os
from pathlib import Path
from secrets import token_urlsafe

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from marketplace.models import Shop
from marketplace.sandbox import REHEARSAL_BUYER_PHONE, REHEARSAL_SELLERS


class Command(BaseCommand):
    help = "Готовит защищённые кабинеты для показа на витрине Астаны."

    def add_arguments(self, parser):
        parser.add_argument("--credentials-file", type=Path, required=True)

    def handle(self, *args, **options):
        entries = json.loads((settings.BASE_DIR / "frontend" / "astana-florists.json").read_text(encoding="utf-8"))
        path = options["credentials_file"]
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError as error:
            raise CommandError("Файл доступов уже существует.") from error

        try:
            with transaction.atomic(), os.fdopen(fd, "w", encoding="utf-8") as output:
                users = get_user_model().objects
                output.write("# Доступы для показа Флоривеи\n\n| Кабинет | Логин | Пароль |\n| --- | --- | --- |\n")
                password = token_urlsafe(24)
                users.create_user(username=REHEARSAL_BUYER_PHONE, password=password, first_name="Покупатель для показа")
                output.write(f"| Покупатель | `{REHEARSAL_BUYER_PHONE}` | `{password}` |\n")

                for entry in entries:
                    handle, name = entry["handle"], entry["name"]
                    phone = REHEARSAL_SELLERS[handle]
                    shop = Shop.objects.select_for_update().get(city__name="Астана", name=name)
                    owner = users.select_for_update().get(pk=shop.owner_id)
                    if owner.is_active or owner.username != f"unclaimed-{handle}" or owner.has_usable_password():
                        raise CommandError(f"К магазину «{name}» уже подключён другой аккаунт.")
                    password = token_urlsafe(24)
                    owner.username = phone
                    owner.first_name = name
                    owner.is_active = True
                    owner.set_password(password)
                    owner.save(update_fields=["username", "first_name", "is_active", "password"])
                    output.write(f"| {name} | `{phone}` | `{password}` |\n")
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.stdout.write(self.style.SUCCESS(f"Готово: {len(entries)} кабинетов и аккаунт покупателя."))
