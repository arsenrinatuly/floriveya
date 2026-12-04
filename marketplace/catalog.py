from datetime import date

from django.conf import settings
from django.db.models import F, Q
from django.utils import timezone
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_safe
from rest_framework import serializers
from rest_framework.decorators import api_view, renderer_classes
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .delivery import available_slots
from .i18n import SITE_LANGUAGE, city_label, tr
from .models import City, Order, Product, Shop
from .reservations import expire_orders, orders_for_products
from .social_links import public_social_links
from .sandbox import REHEARSAL_SELLER_PHONES
from .reviews import shop_reviews

PLACEHOLDERS = {
    "flowers": "tulips.jpg", "sweets": "chocolate.jpg",
    "gifts": "chocolate.jpg", "bouquets": "peonies.jpg",
}


class ShopSerializer(serializers.ModelSerializer):
    logo = serializers.SerializerMethodField()
    deliveryFee = serializers.IntegerField(source="delivery_fee", read_only=True)
    deliveryTerms = serializers.SerializerMethodField()
    deliverySlots = serializers.SerializerMethodField()

    def to_representation(self, shop):
        result = super().to_representation(shop)
        if self.context.get("include_slots"):
            result["invoiceReady"] = shop.owner.is_active and shop.owner.username not in REHEARSAL_SELLER_PHONES
        return result

    def get_deliveryTerms(self, shop):
        return tr(shop.delivery_terms)

    def get_deliverySlots(self, shop):
        if "delivery_day" in self.context:
            return list(available_slots(shop, self.context["now"], start_day=self.context["delivery_day"], days=1))[:1]
        if self.context.get("include_slots"):
            return list(available_slots(shop))
        return list(available_slots(shop, days=2))[:1]

    class Meta:
        model = Shop
        fields = ("id", "name", "logo", "deliveryFee", "deliveryTerms", "deliverySlots")

    def get_logo(self, shop):
        return shop.logo.url if shop.logo else ""


class ProductSerializer(serializers.ModelSerializer):
    image = serializers.SerializerMethodField()
    shop = ShopSerializer()
    stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = ("id", "title", "description", "category", "price", "active", "image", "shop", "stock", "occasions", "colors")

    def to_representation(self, product):
        result = super().to_representation(product)
        if product.category == "flowers":
            result["category"] = Product.Category.BOUQUETS
        language = SITE_LANGUAGE.get()
        result["contentLanguage"] = product.source_language
        if not self.context.get("original") and language != product.source_language:
            translation = next((row for row in product.translations.all() if row.language == language and row.is_current(product)), None)
            if translation:
                result.update(title=translation.title, description=translation.description, contentLanguage=language)
        return result

    def get_stock(self, product):
        return min(product.stock, 10) if product.stock is not None else None

    def get_image(self, product):
        return product.image.url if product.image else "/static/assets/" + PLACEHOLDERS.get(product.category, "hero.jpg")


def public_products():
    return Product.objects.filter(active=True, shop__active=True).select_related("shop__owner").prefetch_related("translations").order_by("-pk")


@api_view(["GET"])
@renderer_classes([JSONRenderer])
def listing(request):
    city = request.query_params.get("city", "")
    if not city.isascii() or not city.isdecimal() or len(city) > 10:
        return Response({"error": tr("Выберите город.")}, status=400)
    expire_orders(Order.objects.filter(shop__city_id=int(city)))
    products = public_products().filter(shop__city_id=int(city))
    category = request.query_params.get("category")
    query = request.query_params.get("q", "").strip()[:100]
    if category in {"flowers", Product.Category.BOUQUETS}:
        products = products.filter(category__in=("flowers", Product.Category.BOUQUETS))
    elif category:
        products = products.filter(category=category)
    if query:
        products = products.filter(
            Q(title__icontains=query) | Q(description__icontains=query) | Q(shop__name__icontains=query) |
            (Q(translations__language=SITE_LANGUAGE.get(), translations__source_title=F("title"),
               translations__source_description=F("description"), translations__source_language=F("source_language")) &
             (Q(translations__title__icontains=query) | Q(translations__description__icontains=query)))
        ).distinct()
    if request.query_params.get("available") == "1":
        products = products.exclude(stock=0)
    max_price = request.query_params.get("max_price", "")
    if max_price:
        if not max_price.isascii() or not max_price.isdecimal() or len(max_price) > 10:
            return Response({"error": tr("Укажите целую сумму в тенге.")}, status=400)
        products = products.filter(price__lte=int(max_price))
    ordering = {"price_asc": ("price", "-pk"), "price_desc": ("-price", "-pk")}
    if fields := ordering.get(request.query_params.get("sort")):
        products = products.order_by(*fields)
    occasion = request.query_params.get("occasion")
    color = request.query_params.get("color")
    if color and color not in Product.Color.values:
        return Response({"error": tr("Выберите цвета из списка.")}, status=400)
    if occasion in Product.Occasion.values or color:
        products = [
            product for product in products
            if (occasion not in Product.Occasion.values or occasion in product.occasions)
            and (not color or color in product.colors)
        ]
    when = request.query_params.get("when")
    exact_date = request.query_params.get("delivery_date")
    context = {}
    if exact_date or when in {"today", "tomorrow"}:
        now = timezone.now()
        day = 0 if when == "today" else 1
        if exact_date:
            try:
                chosen = date.fromisoformat(exact_date)
                day = (chosen - timezone.localdate(now)).days
                if chosen.isoformat() != exact_date or not 0 <= day < settings.BOOKING_DAYS:
                    raise ValueError
            except ValueError:
                return Response({"error": tr("Выберите дату доставки из доступного периода.")}, status=400)
        context = {"delivery_day": day, "now": now}
        matches = {}
        visible = []
        for product in products:
            if product.shop_id not in matches:
                matches[product.shop_id] = any(available_slots(product.shop, now, start_day=day, days=1))
            if product.stock != 0 and matches[product.shop_id]:
                visible.append(product)
        products = visible
    return Response({"products": ProductSerializer(products, many=True, context=context).data})


@api_view(["GET"])
@renderer_classes([JSONRenderer])
def cart_products(request):
    identifiers = request.query_params.get("ids", "").split(",")
    if len(identifiers) > 20 or any(
        not value.isascii() or not value.isdecimal() or len(value) > 19 or not 0 < int(value) < 2**63
        for value in identifiers
    ):
        return Response({"error": tr("Не удалось прочитать товары в корзине.")}, status=400)
    product_ids = [int(value) for value in identifiers]
    expire_orders(orders_for_products(product_ids))
    products = public_products().filter(pk__in=product_ids)
    return Response({"products": ProductSerializer(products, many=True, context={"include_slots": True}).data})


def product_photos(product):
    return [{"id": photo.pk, "image": photo.image.url} for photo in product.photos.all()]


def product_payload(product):
    return {
        "type": "product", "city": product.shop.city_id, "cityName": city_label(product.shop.city.name, product.shop.city.name_kk),
        "product": {**ProductSerializer(product, context={"include_slots": True}).data, "photos": product_photos(product)},
    }


@ensure_csrf_cookie
@require_safe
def product_page(request, pk):
    expire_orders(orders_for_products([pk]))
    product = get_object_or_404(public_products().select_related("shop__city"), pk=pk)
    data = product_payload(product)
    return render(request, "index.html", {
        "page_data": data, "page_title": data["product"]["title"],
        "page_description": data["product"]["description"],
    })


@ensure_csrf_cookie
@require_safe
def shop_page(request, pk):
    shop = get_object_or_404(Shop.objects.select_related("city"), pk=pk, active=True)
    expire_orders(Order.objects.filter(shop=shop))
    return render(request, "index.html", {
        "page_data": {
            "type": "shop", "city": shop.city_id, "cityName": city_label(shop.city.name, shop.city.name_kk),
            "shop": {**ShopSerializer(shop).data, "socialLinks": public_social_links(shop.social_links)},
            "products": ProductSerializer(public_products().filter(shop=shop), many=True).data,
            "reviews": shop_reviews(shop),
        },
        "page_title": shop.name, "page_description": tr("Букеты и подарки от магазина {shop} · {city}").format(shop=shop.name, city=city_label(shop.city.name, shop.city.name_kk)),
    })


@ensure_csrf_cookie
@require_safe
def city_page(request, pk):
    city = get_object_or_404(City, pk=pk)
    return render(request, "index.html", {
        "page_data": {"type": "city", "city": city.pk, "cityName": city_label(city.name, city.name_kk)},
        "page_title": f'{tr("Цветы и подарки")} · {city_label(city.name, city.name_kk)}',
    })


@ensure_csrf_cookie
@require_safe
def catalog_page(request):
    return render(request, "index.html", {
        "page_data": {"type": "catalog"}, "page_title": tr("Цветы и подарки"),
    })


@ensure_csrf_cookie
@require_safe
def astana_florists_page(request):
    return render(request, "index.html", {
        "page_data": {"type": "astana-florists"},
        "page_title": tr("Цветочные Астаны"),
        "page_description": tr("Локальные цветочные Астаны с примерами букетов, ценами из Instagram и контактами."),
    })
