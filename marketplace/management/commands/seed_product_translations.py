from django.core.management.base import BaseCommand

from marketplace.models import Product, ProductTranslation
from marketplace.product_translation import translation_snapshot

from .load_demo import PRODUCTS


TRANSLATIONS = {
    "Пионовый этюд": {
        "en": ("Peony Study", "Pink peonies, daisies and eucalyptus. A virtual bouquet sample."),
        "kk": ("Таушымылдық өрнегі", "Қызғылт таушымылдықтар, түймедақтар және эвкалипт. Гүлшоқтың виртуалды үлгісі."),
    },
    "Розовое письмо": {
        "en": ("Pink Letter", "Peonies and ranunculus."),
        "kk": ("Қызғылт хат", "Таушымылдықтар мен ранункулюстер."),
    },
    "Белое утро": {
        "en": ("White Morning", "An armful of white tulips."),
        "kk": ("Ақ таң", "Бір құшақ ақ қызғалдақ."),
    },
    "Коробка радости": {
        "en": ("Box of Joy", "Assorted chocolate truffles."),
        "kk": ("Қуаныш қорабы", "Шоколад трюфельдерінің жиынтығы."),
    },
    "Трюфели к букету": {
        "en": ("Truffles for Your Bouquet", "Chocolate truffles in a gift box."),
        "kk": ("Гүлшоққа арналған трюфельдер", "Сыйлық қорабындағы шоколад трюфельдері."),
    },
    "Нежный комплимент": {
        "en": ("Sweet Compliment", "A pink bouquet with ranunculus."),
        "kk": ("Нәзік ілтипат", "Ранункулюс қосылған қызғылт гүлшоқ."),
    },
    "Тюльпаны к чаю": {
        "en": ("Tulips for Tea", "White tulips in wrapping."),
        "kk": ("Шайға арналған қызғалдақтар", "Қаптамаға оралған ақ қызғалдақтар."),
    },
    "Шоколад в подарок": {
        "en": ("Chocolate Gift", "A box of chocolate candies."),
        "kk": ("Сыйлыққа шоколад", "Бір қорап шоколад кәмпиттері."),
    },
}


class Command(BaseCommand):
    help = "Adds reviewed translations to unchanged sample products."

    def handle(self, *args, **options):
        count = 0
        for city, shop, _, title, description, category, _, _ in PRODUCTS:
            products = Product.objects.filter(
                shop__city__name=city, shop__name=shop, title=title,
                description=description, category=category, source_language="ru",
            )
            for product in products:
                for language, (translated_title, translated_description) in TRANSLATIONS[title].items():
                    _, created = ProductTranslation.objects.get_or_create(
                        product=product, language=language, defaults={
                            **translation_snapshot(product), "title": translated_title,
                            "description": translated_description, "manual": True,
                        },
                    )
                    count += int(created)
        self.stdout.write(self.style.SUCCESS(f"Added {count} product translations."))
