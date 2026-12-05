import json

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from marketplace.management.commands.load_demo import ACCOUNTS as DEMO_ACCOUNTS, PRODUCTS as DEMO_PRODUCTS
from marketplace.models import City, Product, ProductTranslation, Shop
from marketplace.sandbox import TEST_SELLER_PHONE


DESCRIPTION = (
    "Состав и условия доставки подтвердит магазин перед выставлением счёта.",
    "Дүкен шот жіберер алдында құрамын және жеткізу шарттарын растайды.",
    "The shop will confirm the arrangement and delivery details before invoicing.",
)


class Command(BaseCommand):
    help = "Публикует букеты цветочных Астаны и снимает с витрины исходные демотовары."

    @transaction.atomic
    def handle(self, *args, **options):
        root = settings.BASE_DIR
        entries = json.loads((root / "frontend" / "astana-florists.json").read_text(encoding="utf-8"))
        city = City.objects.select_for_update().filter(name="Астана").first()
        if city is None:
            raise CommandError("Сначала загрузите города командой load_cities.")

        added = 0
        logos = 0
        # The existing catalog presents the newest product first.
        for entry in reversed(entries):
            shop = self.resolve_shop(city, entry)
            if not shop.logo:
                logo = root / "static" / "assets" / entry["logo"]
                shop.logo.save(f"astana-{entry['handle']}{logo.suffix}", ContentFile(logo.read_bytes()))
                logos += 1
            product, created = Product.objects.get_or_create(
                shop=shop, title=entry["example"][0],
                defaults={
                    "description": DESCRIPTION[0], "category": Product.Category.BOUQUETS,
                    "price": entry["price"], "colors": entry["colors"],
                },
            )
            if not created:
                continue
            photo = root / "static" / "assets" / entry["photo"]
            product.image.save(f"astana-{entry['handle']}{photo.suffix}", ContentFile(photo.read_bytes()))
            ProductTranslation.objects.bulk_create([
                ProductTranslation(
                    product=product, language=language, title=entry["example"][index],
                    description=DESCRIPTION[index], source_title=product.title,
                    source_description=product.description, source_language=product.source_language, manual=True,
                )
                for index, language in enumerate(("kk", "en"), start=1)
            ])
            added += 1

        archived = 0
        for city_name, shop_name, _, title, *_ in DEMO_PRODUCTS:
            archived += Product.objects.filter(
                active=True, shop__city__name=city_name, shop__name=shop_name,
                shop__owner__username=TEST_SELLER_PHONE, title=title,
            ).update(active=False)
        disabled_accounts = sum(
            get_user_model().objects.filter(username=phone, first_name=name, is_active=True).update(is_active=False)
            for phone, name, _ in DEMO_ACCOUNTS
        )
        self.stdout.write(self.style.SUCCESS(
            f"Букетов добавлено: {added}. Логотипов добавлено: {logos}. Демотоваров снято: {archived}. Демоаккаунтов отключено: {disabled_accounts}."
        ))

    def resolve_shop(self, city, entry):
        shops = Shop.objects.filter(city=city, name=entry["name"])
        try:
            return shops.get()
        except Shop.MultipleObjectsReturned as error:
            raise CommandError(f"Найдено несколько магазинов «{entry['name']}».") from error
        except Shop.DoesNotExist:
            pass

        # Each shop has its own order queue. Ownership is assigned to a verified seller account during onboarding.
        owner = get_user_model().objects.create_user(
            username=f"unclaimed-{entry['handle']}", is_active=False,
        )
        socials = {"instagram": f"https://instagram.com/{entry['handle']}"}
        if entry.get("whatsapp"):
            socials["whatsapp"] = f"https://wa.me/{entry['whatsapp']}"
        return Shop.objects.create(city=city, name=entry["name"], owner=owner, social_links=socials)
