import io
import os

from PIL import Image, ImageDraw
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.crypto import get_random_string

from marketplace.models import City, Product, ProductPhoto, Shop
from marketplace.sandbox import TEST_BUYER_PHONE, TEST_SELLER_PHONE


ACCOUNTS = (
    (TEST_BUYER_PHONE, "Демо-покупатель", "Flori-Buyer-2026!"),
    (TEST_SELLER_PHONE, "Демо-продавец", "Flori-Shop-2026!"),
)
PRODUCTS = (
    ("Алматы", "Мята и пион", "#963e65", "Пионовый этюд", "Розовые пионы, ромашки и эвкалипт. Виртуальный образец букета.", "bouquets", 23900, "peony-study/view-0.jpg"),
    ("Алматы", "Мята и пион", "#963e65", "Розовое письмо", "Пионы и ранункулюсы", "bouquets", 24900, "peonies.jpg"),
    ("Алматы", "Белая ветка", "#44715b", "Белое утро", "Охапка белых тюльпанов", "bouquets", 15900, "tulips.jpg"),
    ("Алматы", "Малиновый сад", "#934035", "Коробка радости", "Ассорти шоколадных трюфелей", "sweets", 8500, "chocolate.jpg"),
    ("Алматы", "Мята и пион", "#963e65", "Трюфели к букету", "Шоколадные трюфели в подарочной коробке", "sweets", 5900, "chocolate.jpg"),
    ("Астана", "Мята и пион", "#963e65", "Нежный комплимент", "Розовый букет с ранункулюсами", "bouquets", 21900, "peonies.jpg"),
    ("Астана", "Белая ветка", "#44715b", "Тюльпаны к чаю", "Белые тюльпаны в упаковке", "bouquets", 14900, "tulips.jpg"),
    ("Шымкент", "Малиновый сад", "#934035", "Шоколад в подарок", "Коробка шоколадных конфет", "sweets", 8500, "chocolate.jpg"),
)


COLORS_BY_TITLE = {
    "Пионовый этюд": ["white", "pink"],
    "Розовое письмо": ["pink"],
    "Белое утро": ["white"],
    "Нежный комплимент": ["pink"],
    "Тюльпаны к чаю": ["white"],
}

OCCASIONS_BY_CATEGORY = {
    "bouquets": ["birthday", "just-because"],
    "sweets": ["birthday", "thanks"],
}


def logo_for(color):
    image = Image.new("RGB", (128, 128), "#fff2f5")
    draw = ImageDraw.Draw(image)
    for x, y in [(64, 38), (88, 57), (79, 84), (49, 84), (40, 57)]:
        draw.ellipse((x - 17, y - 17, x + 17, y + 17), fill=color)
    draw.ellipse((56, 56, 72, 72), fill="#fff2f5")
    output = io.BytesIO()
    image.save(output, "PNG")
    return ContentFile(output.getvalue())


class Command(BaseCommand):
    help = "Добавляет тестовые аккаунты и каталог в отдельную демобазу."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG and not settings.PUBLIC_DEMO:
            raise CommandError("Команда разрешена только локально или при FLORIVEYA_PUBLIC_DEMO=1.")
        call_command("load_cities")
        for phone, name, password in ACCOUNTS:
            account, created = get_user_model().objects.get_or_create(username=phone, defaults={"first_name": name})
            if not created and account.first_name != name:
                raise CommandError(f"Телефон уже занят: {phone}. Используйте отдельную демобазу.")
            if created:
                role = "BUYER" if phone == TEST_BUYER_PHONE else "SELLER"
                configured = os.environ.get(f"FLORIVEYA_DEMO_{role}_PASSWORD")
                account.set_password(configured or (password if settings.DEBUG else get_random_string(32)))
                account.save(update_fields=["password"])
        seller = account
        for city, name, color, title, description, category, price, photo in PRODUCTS:
            shop, _ = Shop.objects.get_or_create(
                city=City.objects.get(name=city), owner=seller, name=name,
                defaults={
                    "delivery_fee": 1500, "delivery_terms": "Доставка по городу. Время согласует магазин.",
                    "delivery_days": list(range(7)), "delivery_windows": ["13:00-16:00", "16:00-19:00"],
                },
            )
            if not shop.logo:
                shop.logo.save(f"demo-logo-{shop.pk}.png", logo_for(color))
            product, created = Product.objects.get_or_create(
                shop=shop, title=title, defaults={
                    "description": description, "category": category, "price": price,
                    "occasions": ["thanks", "just-because"] if photo == "tulips.jpg" else OCCASIONS_BY_CATEGORY[category],
                    "colors": COLORS_BY_TITLE.get(title, []),
                },
            )
            if created or not product.image:
                content = (settings.BASE_DIR / "static" / "assets" / photo).read_bytes()
                product.image.save(f"demo-{product.pk}.jpg", ContentFile(content))
            if photo != "peony-study/view-0.jpg":
                continue
            if product.description in {
                "Розовые пионы, ромашки и эвкалипт. Виртуальный образец с обзором в 360°.",
                "Розовые пионы, ромашки и эвкалипт. Виртуальный образец для просмотра в 3D.",
            }:
                product.description = description
                product.save(update_fields=["description"])
            if not product.photos.exists():
                for index in range(1, 6):
                    filename = f"view-{index}.jpg"
                    content = (settings.BASE_DIR / "static" / "assets" / "peony-study" / filename).read_bytes()
                    extra = ProductPhoto(product=product)
                    extra.image.save(f"peony-{product.pk}-{filename}", ContentFile(content))
        self.stdout.write(self.style.SUCCESS("Добавлены демокаталог и два тестовых аккаунта."))
