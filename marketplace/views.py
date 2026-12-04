import io
import json
import re
import uuid
from datetime import datetime, timedelta

from PIL import Image, ImageOps
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.auth import authenticate, get_user_model, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.db.models import Exists, F, OuterRef, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone, translation
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import City, Order, OrderBouquetPhoto, OrderItem, OrderReview, OrderReviewPhoto, Product, ProductPhoto, ProductTranslation, Shop, ShopApplication, SignupConsent
from .auth_limits import clear_account_attempts, client_bucket, retry_later, throttle
from .delivery import WINDOWS, available_slots
from .geolocation import detect_city
from .i18n import LANGUAGES, SITE_LANGUAGE, city_label, tr
from .product_translation import refresh_translations, translation_snapshot
from .catalog import ProductSerializer, ShopSerializer, product_photos
from .reservations import expire_orders, finish_order, orders_for_products
from .sandbox import (
    REHEARSAL_BUYER_PHONE, REHEARSAL_HANDLES, REHEARSAL_SELLER_PHONES,
    SHARED_TEST_HANDLES, TEST_BUYER_PHONE, seller_order_scope,
)
from .reviews import review_data
from .social_links import normalize_social_links, public_social_links

User = get_user_model()
LEGAL_REVISION = "2026-11-29"


def fail(message, status=400):
    return JsonResponse({"error": tr(message)}, status=status)


def csrf_failure(request, reason=""):
    return fail("Сессия обновилась. Перезагрузите страницу и повторите действие.", 403)


def payload(request):
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeError):
        return {}
    return data if isinstance(data, dict) else {}


def text(data, field):
    value = data.get(field)
    return value.strip() if isinstance(value, str) else ""


def phone_number(value):
    if not re.fullmatch(r"\+?[\d ()-]+", value, flags=re.ASCII):
        return None
    digits = re.sub(r"\D", "", value, flags=re.ASCII)
    if value.startswith("+") and not digits.startswith("7"):
        return None
    if digits.startswith("8"):
        digits = "7" + digits[1:]
    return "+" + digits if re.fullmatch(r"7[67]\d{9}", digits) else None


def profile(user):
    if not user.is_authenticated:
        return None
    return {
        "sharedTestAccount": settings.PUBLIC_DEMO and user.username in SHARED_TEST_HANDLES,
        "name": user.first_name or user.username,
        "phone": user.username,
        "rehearsal": user.username == REHEARSAL_BUYER_PHONE,
        "seller": Shop.objects.filter(owner=user).exists(),
    }


@ensure_csrf_cookie
@never_cache
def page(request):
    return render(request, "index.html")


@require_http_methods(["GET", "HEAD"])
def legal_page(request, document):
    title = tr({"terms": "Пользовательское соглашение", "privacy": "Политика конфиденциальности"}[document])
    return render(request, "legal.html", {
        "page_title": title, "document": document, "legal_partial": f"legal/{document}.{SITE_LANGUAGE.get()}.html", "public_preview": settings.PUBLIC_DEMO,
        "legal_labels": {key: tr(value) for key, value in {
            "catalog": "Каталог", "language": "Язык сайта", "revised": "Редакция от",
            "date": "29 ноября 2026 года", "operator": "Оператор площадки",
            "preview": "Витрина позволяет пройти оформление заказа без списания средств и фактической доставки.",
            "contact": "Обращения", "email": "Связаться с оператором можно по адресу",
            "documents": "Документы", "terms": "Пользовательское соглашение", "privacy": "Политика конфиденциальности",
        }.items()},
        "operator": settings.PLATFORM_OPERATOR, "contact": settings.PLATFORM_CONTACT, "revision": LEGAL_REVISION,
    })


@require_GET
@never_cache
def bootstrap(request):
    offers = Product.objects.filter(shop__city_id=OuterRef("pk"), shop__active=True, active=True).exclude(stock=0)
    cities = list(City.objects.annotate(has_offers=Exists(offers)).values("id", "name", "name_kk", "region", "has_offers"))
    today = timezone.localdate()
    return JsonResponse({
        "user": profile(request.user),
        "bookingStart": today.isoformat(),
        "bookingEnd": (today + timedelta(days=settings.BOOKING_DAYS - 1)).isoformat(),
        "detectedCity": detect_city(request, cities),
        "publicDemo": settings.PUBLIC_DEMO,
        "cities": [
            {**city, "name_ru": city["name"], "name": city_label(city["name"], city["name_kk"])}
            for city in cities
        ],
        "colors": [{"id": key, "name": tr(name)} for key, name in Product.Color.choices],
        "occasions": [{"id": key, "name": tr(name)} for key, name in Product.Occasion.choices],
        "categories": [{"id": key, "name": tr(value)} for key, value in Product.Category.choices],
    })


@require_POST
@never_cache
def account(request, action):
    if action == "logout":
        logout(request)
        return JsonResponse({"user": None})
    if action == "password":
        return change_password(request)
    if action not in {"login", "signup"}:
        return fail("Страница не найдена.", 404)

    data = payload(request)
    phone = phone_number(text(data, "phone"))
    password = data.get("password")
    fields = {}
    if not phone:
        fields["phone"] = "Введите казахстанский номер в формате +7 700 000 00 00."
    if not isinstance(password, str) or not 0 < len(password) <= 128:
        fields["password"] = "Введите пароль длиной до 128 символов."
    if fields:
        return JsonResponse({"error": tr("Проверьте поля формы."), "fields": {key: tr(value) for key, value in fields.items()}}, status=400)
    shared = settings.PUBLIC_DEMO and phone in SHARED_TEST_HANDLES
    if action == "signup" and (shared or phone in REHEARSAL_HANDLES):
        return fail("Этот номер уже используется. Войдите или укажите другой номер.", 409)
    identity = f"{phone}:{client_bucket(request)}" if shared else phone
    if (seconds := throttle(request, action, identity)) is not None:
        return retry_later(seconds)
    if action == "signup":
        if data.get("acceptedTerms") is not True:
            return fail("Для регистрации примите условия использования и обработки данных.")
        name = text(data, "name")
        if not 1 <= len(name) <= 60:
            return fail("Введите имя длиной до 60 символов.")
        user = User(username=phone, first_name=name)
        try:
            with translation.override(SITE_LANGUAGE.get()):
                validate_password(password, user)
            with transaction.atomic():
                user.set_password(password)
                user.save(force_insert=True)
                SignupConsent.objects.create(user=user, revision=LEGAL_REVISION)
        except ValidationError as error:
            return JsonResponse({"error": tr("Проверьте пароль."), "fields": {"password": " ".join(error.messages)}}, status=400)
        except IntegrityError:
            return fail("Этот номер уже зарегистрирован.", 409)
    else:
        user = authenticate(request, username=phone, password=password)
        if user is None:
            return fail("Неверный телефон или пароль.", 401)
        clear_account_attempts(action, identity)
    login(request, user)
    return JsonResponse({"user": profile(user)})


def change_password(request):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    if settings.PUBLIC_DEMO and request.user.username in SHARED_TEST_HANDLES:
        return fail("Для этого аккаунта смена пароля недоступна.", 403)
    data = payload(request)
    current, password = data.get("currentPassword"), data.get("password")
    if any(not isinstance(value, str) or not 0 < len(value) <= 128 for value in (current, password)):
        return fail("Введите текущий и новый пароли.")
    if (seconds := throttle(request, "password", str(request.user.pk))) is not None:
        return retry_later(seconds)
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=request.user.pk)
        if not user.check_password(current):
            return fail("Текущий пароль неверен.", 400)
        if current == password:
            return fail("Укажите новый пароль.")
        try:
            with translation.override(SITE_LANGUAGE.get()):
                validate_password(password, user)
        except ValidationError as error:
            return fail(" ".join(error.messages))
        user.set_password(password)
        user.save(update_fields=["password"])
    clear_account_attempts("password", str(user.pk))
    update_session_auth_hash(request, user)
    return JsonResponse({"ok": True})


@never_cache
@csrf_protect
def admin_login(request):
    if request.method == "POST":
        username = text(request.POST, "username").casefold()[:150]
        if (seconds := throttle(request, "admin", username)) is not None:
            return retry_later(seconds)
        response = admin.site.login(request)
        if request.user.is_authenticated and request.user.is_staff:
            clear_account_attempts("admin", username)
        return response
    return admin.site.login(request)


def order_data(order, seller=False):
    invoice = order.invoice
    if settings.PUBLIC_DEMO and invoice:
        invoice = tr("Зарегистрирован")
    language = SITE_LANGUAGE.get()
    items = [
        {"product": item.product_id, "title": item.localized_titles.get(language, item.title),
         "unitPrice": item.unit_price, "quantity": item.quantity}
        for item in order.items.all()
    ]
    title = items[0]["title"] if items else order.title
    data = {
        "items": items or [{"product": order.product_id, "title": order.title, "unitPrice": order.price, "quantity": 1}],
        "id": str(order.pk), "title": title, "city": city_label(order.city), "price": order.price,
        "deliveryFee": order.delivery_fee, "deliveryTerms": tr(order.delivery_terms),
        "deliverySlot": order.delivery_slot, "postcard": order.postcard,
        "bouquetPhoto": f"/api/orders/{order.pk}/bouquet-photo/?v={int(order.bouquet_photo_at.timestamp() * 1_000_000)}"
        if order.bouquet_photo_at else "",
        "bouquetPhotoAt": order.bouquet_photo_at.isoformat() if order.bouquet_photo_at else None,
        "total": order.price + order.delivery_fee if order.delivery_fee is not None else None,
        "status": order.status, "statusLabel": tr(order.get_status_display()),
        "invoice": invoice if order.status not in {Order.Status.CANCELLED, Order.Status.EXPIRED} else "",
        "invoiceDueAt": order.invoice_due_at.isoformat() if order.invoice_due_at else None,
        "preview": settings.PUBLIC_DEMO,
        "rehearsal": order.buyer.username == REHEARSAL_BUYER_PHONE if seller else False,
        "address": "" if settings.PUBLIC_DEMO else order.address, "note": order.note, "createdAt": order.created_at.isoformat(),
        "recipientName": order.recipient_name, "recipientPhone": order.recipient_phone,
        "history": [
            {"label": tr(label), "at": at.isoformat()}
            for label, at in (
                ("Заказ оформлен", order.created_at), ("Счёт выставлен", order.invoiced_at),
                ("Заказ подтверждён", order.confirmed_at), ("Магазин начал сборку", order.preparing_at),
                ("Добавлено фото букета", order.bouquet_photo_at),
                ("Заказ передан в доставку", order.dispatched_at), ("Заказ вручён", order.delivered_at),
                ("Срок ожидания счёта истёк" if order.status == Order.Status.EXPIRED else "Заказ отменён", order.cancelled_at),
            ) if at is not None
        ],
        "shop": ShopSerializer(order.shop).data,
    }
    if not settings.PUBLIC_DEMO:
        data["phone" if seller else "invoicePhone"] = order.phone
    if not seller and order.status == Order.Status.DELIVERED:
        review = getattr(order, "review", None)
        data["review"] = review_data(review) if review else None
    return data


def requested_items(data):
    if "items" not in data:
        entries = [{"product": data.get("product"), "quantity": 1}]
    else:
        entries = data["items"]
    if not isinstance(entries, list) or not 1 <= len(entries) <= 20:
        raise ValueError
    quantities = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError
        product, quantity = entry.get("product"), entry.get("quantity")
        if type(product) is not int or not 0 < product < 2**63 or product in quantities:
            raise ValueError
        if type(quantity) is not int or not 1 <= quantity <= 10:
            raise ValueError
        quantities[product] = quantity
    return quantities


@require_http_methods(["GET", "POST"])
@never_cache
def orders(request):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    if request.method == "GET":
        orders = request.user.orders.all()
        expire_orders(orders)
        return JsonResponse({"orders": [order_data(order) for order in orders.select_related("shop", "review").prefetch_related("items")]})
    data = payload(request)
    address = text(data, "address")
    note = text(data, "note")
    phone = phone_number(text(data, "phone"))
    recipient_name = text(data, "recipientName")
    recipient_number = text(data, "recipientPhone")
    recipient_phone = phone_number(recipient_number) if recipient_number else ""
    try:
        request_id = uuid.UUID(text(data, "requestId"))
    except ValueError:
        return fail("Не удалось прочитать идентификатор заказа.")
    if settings.PUBLIC_DEMO:
        phone, address, note = TEST_BUYER_PHONE, "", ""
        recipient_name, recipient_phone = "", ""
    postcard = data.get("postcard", "")
    if not isinstance(postcard, str) or len(postcard.strip()) > 250:
        return fail("Текст открытки должен занимать не больше 250 символов.")
    if recipient_phone is None or len(recipient_name) > 80:
        return fail("Проверьте имя и номер телефона получателя.")
    if not phone or (not settings.PUBLIC_DEMO and not 4 <= len(address) <= 250) or len(note) > 500:
        return fail("Проверьте номер телефона, адрес доставки и комментарий.")
    try:
        quantities = requested_items(data)
    except ValueError:
        return fail("Проверьте товары и количество в заказе.")
    # Release expired stock before acquiring product locks for the new order.
    expire_orders(orders_for_products(quantities))
    return place_order(request.user, request_id, quantities, data, {
        "phone": phone, "address": address, "note": note,
        "recipient_name": recipient_name, "recipient_phone": recipient_phone, "postcard": postcard.strip(),
    })


@transaction.atomic
def place_order(buyer, request_id, quantities, data, contacts):
    duplicate = buyer.orders.filter(request_id=request_id).select_related("shop").prefetch_related("items")
    if existing := duplicate.first():
        return JsonResponse({"order": order_data(existing)})
    available = Product.objects.select_related("shop__city").select_for_update(of=("self",)).filter(
        pk__in=quantities, active=True, shop__active=True,
    ).order_by("pk").prefetch_related("translations")
    products = {product.pk: product for product in available}
    # A retry can have reached the lock before its first request committed.
    if existing := duplicate.first():
        return JsonResponse({"order": order_data(existing)})
    if len(products) != len(quantities):
        return fail("Один из товаров больше недоступен. Проверьте корзину.", 409)

    first = products[next(iter(quantities))]
    shop = first.shop
    rehearsal = buyer.username == REHEARSAL_BUYER_PHONE
    if rehearsal and shop.owner.username not in REHEARSAL_SELLER_PHONES:
        return fail("Для показа выберите одну из подключённых цветочных Астаны.", 409)
    if any(product.shop_id != shop.pk for product in products.values()):
        return fail("В одном заказе могут быть товары только одного магазина.")

    for product_id, quantity in quantities.items():
        product = products[product_id]
        if product.stock is not None and quantity > product.stock:
            return fail(tr("Не хватает товара «{title}». Проверьте количество в корзине.").format(title=product.title), 409)

    lines = [
        {"product": product_id, "quantity": quantity, "unitPrice": products[product_id].price}
        for product_id, quantity in quantities.items()
    ]
    subtotal = sum(line["unitPrice"] * line["quantity"] for line in lines)
    if subtotal > 2_000_000_000:
        return fail("Сумма заказа слишком велика. Уменьшите количество товаров.")
    fee = shop.delivery_fee
    quote = {"price": subtotal, "deliveryFee": fee}
    if "items" in data:
        quote["items"] = lines
    if ("items" in data or fee is not None or "quote" in data) and quote != data.get("quote"):
        return fail("Стоимость изменилась. Обновите цены и проверьте сумму перед заказом.", 409)
    requested = data.get("deliverySlot", "")
    now = timezone.now()
    deadline = now + timedelta(hours=settings.INVOICE_WAIT_HOURS)
    if requested:
        slot = next((option for option in available_slots(shop, now) if option["id"] == requested), None)
        if slot is None:
            return fail("Этот интервал больше недоступен. Обновите страницу и выберите другое время.", 409)
        deadline = min(deadline, datetime.fromisoformat(slot["startsAt"]))
    elif requested != "":
        return fail("Проверьте интервал доставки.")
    order, created = Order.objects.get_or_create(
        buyer=buyer, request_id=request_id,
        defaults={
            "product": first, "shop": shop, "title": first.title, "city": shop.city.name,
            "price": subtotal, **contacts,
            "delivery_fee": fee, "delivery_terms": shop.delivery_terms,
            "invoice_due_at": deadline, "delivery_slot": requested,
        },
    )
    if created:
        for product_id in sorted(quantities):
            if not rehearsal and products[product_id].stock is not None:
                Product.objects.filter(pk=product_id).update(stock=F("stock") - quantities[product_id])
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order, product=products[line["product"]], title=products[line["product"]].title,
                localized_titles={
                    entry.language: entry.title for entry in products[line["product"]].translations.all()
                    if entry.is_current(products[line["product"]])
                },
                unit_price=line["unitPrice"], quantity=line["quantity"],
                stock_reserved=not rehearsal and products[line["product"]].stock is not None,
            ) for line in lines
        ])
    return JsonResponse({"order": order_data(order)}, status=201 if created else 200)


@require_POST
@never_cache
def cancel_order(request, order_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    orders = request.user.orders.filter(pk=order_id)
    if not orders.exists():
        return fail("Заказ не найден.", 404)
    target = orders.filter(pk=order_id)
    expire_orders(target)
    if not finish_order(target.filter(status=Order.Status.NEW), order_id, Order.Status.CANCELLED):
        return fail("Покупатель может отменить заказ до выставления счёта.", 409)
    return JsonResponse({"order": order_data(orders.select_related("shop").prefetch_related("items").get())})


def application_data(application):
    if application is None:
        return None
    return {
        "id": application.pk, "name": application.name, "city": city_label(application.city.name, application.city.name_kk),
        "status": application.status, "statusLabel": tr(application.get_status_display()),
    }


@require_http_methods(["GET", "POST"])
@never_cache
@transaction.atomic
def seller_application(request):
    user = request.user
    if not user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    applications = ShopApplication.objects.filter(owner=user).select_related("city")
    if request.method == "GET":
        return JsonResponse({"application": application_data(applications.first()), "user": profile(user)})
    if settings.PUBLIC_DEMO and user.username in SHARED_TEST_HANDLES:
        return fail("Для подачи заявки войдите в личный аккаунт.", 403)
    User.objects.select_for_update().only("pk").get(pk=user.pk)
    if Shop.objects.filter(owner=user).exists():
        return fail("К аккаунту уже подключён магазин.", 409)
    data = payload(request)
    name, city_id = text(data, "name"), data.get("city")
    if not 1 <= len(name) <= 100 or type(city_id) is not int or not 0 < city_id < 2**63:
        return fail("Укажите название и город магазина.")
    city = City.objects.filter(pk=city_id).first()
    if city is None:
        return fail("Выберите город из списка.")
    application, created = applications.get_or_create(
        status=ShopApplication.Status.PENDING, defaults={"owner": user, "name": name, "city": city},
    )
    return JsonResponse({"application": application_data(application)}, status=201 if created else 200)


def seller_shop_data(shop):
    return {
        **ShopSerializer(shop).data, "city": city_label(shop.city.name, shop.city.name_kk),
        "deliveryDays": shop.delivery_days, "deliveryWindows": shop.delivery_windows,
        "socialLinks": public_social_links(shop.social_links),
        "windowOptions": WINDOWS,
    }


@require_GET
@never_cache
def seller(request):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    shops = Shop.objects.filter(owner=request.user).select_related("city")
    if not shops.exists():
        return fail("К вашему аккаунту пока не подключён магазин.", 403)
    products = Product.objects.filter(shop__in=shops).select_related("shop").prefetch_related("photos", "translations").order_by("-pk")
    incoming = Order.objects.filter(seller_order_scope(request.user))
    expire_orders(incoming)
    incoming = incoming.select_related("shop", "buyer").prefetch_related("items")
    return JsonResponse({
        "shops": [seller_shop_data(shop) for shop in shops],
        "products": [seller_product_data(product) for product in products],
        "orders": [order_data(order, seller=True) for order in incoming],
    })


@require_GET
@never_cache
def seller_shop_orders(request, shop_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    shop = Shop.objects.filter(pk=shop_id, owner=request.user).first()
    if shop is None:
        return fail("Магазин не найден.", 404)
    incoming = Order.objects.filter(seller_order_scope(request.user), shop=shop)
    expire_orders(incoming)
    incoming = incoming.select_related("shop", "buyer").prefetch_related("items")
    return JsonResponse({"orders": [order_data(order, seller=True) for order in incoming]})


@require_POST
@never_cache
def seller_delivery(request, shop_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    shop = Shop.objects.filter(pk=shop_id, owner=request.user).first()
    if shop is None:
        return fail("Магазин не найден.", 404)
    data = payload(request)
    if "deliveryFee" not in data:
        return fail("Укажите стоимость доставки.")
    fee = data["deliveryFee"]
    if fee is not None and (type(fee) is not int or not 0 <= fee <= 1_000_000):
        return fail("Укажите стоимость доставки от 0 до 1 000 000 ₸.")
    terms = text(data, "deliveryTerms")
    if not isinstance(data.get("deliveryTerms", ""), str) or len(terms) > 300:
        return fail("Условия доставки должны занимать не больше 300 символов.")
    days = data.get("deliveryDays", shop.delivery_days)
    windows = data.get("deliveryWindows", shop.delivery_windows)
    if not isinstance(days, list) or len(days) > 7 or any(type(day) is not int or day not in range(7) for day in days):
        return fail("Выберите дни доставки.")
    if not isinstance(windows, list) or len(windows) > len(WINDOWS) or any(window not in WINDOWS for window in windows):
        return fail("Проверьте интервалы доставки.")
    if bool(days) != bool(windows):
        return fail("Выберите хотя бы один день и интервал или снимите отметки, чтобы согласовывать время вручную.")
    shop.delivery_days, shop.delivery_windows = sorted(set(days)), [window for window in WINDOWS if window in windows]
    shop.delivery_fee = fee
    shop.delivery_terms = terms
    shop.save(update_fields=["delivery_fee", "delivery_terms", "delivery_days", "delivery_windows"])
    return JsonResponse({"shop": seller_shop_data(shop)})


@require_POST
@never_cache
def seller_social_links(request, shop_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    shop = Shop.objects.filter(pk=shop_id, owner=request.user).first()
    if shop is None:
        return fail("Магазин не найден.", 404)
    try:
        links = normalize_social_links(payload(request).get("socialLinks"))
    except ValueError:
        return fail("Проверьте ссылки на профили. Используйте HTTPS и адрес нужной соцсети.")
    shop.social_links = links
    shop.save(update_fields=["social_links"])
    return JsonResponse({"shop": seller_shop_data(shop)})


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["title", "description", "category", "price", "image", "active"]

    def clean_price(self):
        price = self.cleaned_data["price"]
        if not 1 <= price <= 10_000_000:
            raise forms.ValidationError("Укажите цену от 1 до 10 000 000 ₸.")
        return price

    def clean_image(self):
        image = self.cleaned_data["image"]
        if "image" not in self.files:
            return image
        return prepare_photo(image)


def prepare_photo(image):
    if image.size > 5 * 1024 * 1024:
        raise forms.ValidationError("Фотография должна быть не больше 5 МБ.")
    if image.image.width * image.image.height > 24_000_000:
        raise forms.ValidationError("Уменьшите разрешение фотографии.")
    try:
        with Image.open(image) as source:
            photo = ImageOps.exif_transpose(source)
            photo.thumbnail((1600, 1600))
            output = io.BytesIO()
            photo.convert("RGB").save(output, "JPEG", quality=86)
    except (OSError, ValueError) as error:
        raise forms.ValidationError("Не удалось открыть фотографию.") from error
    return ContentFile(output.getvalue(), name=f"{uuid.uuid4()}.jpg")


def seller_product_data(product):
    return {
        **ProductSerializer(product, context={"original": True}).data, "photos": product_photos(product), "stock": product.stock,
        "sourceLanguage": product.source_language,
        "translations": {
            row.language: {"title": row.title, "description": row.description,
                           "manual": row.manual, "stale": not row.is_current(product)}
            for row in product.translations.all()
        },
    }


@require_http_methods(["GET", "POST"])
@never_cache
def seller_product(request, shop_id, product_id=None):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    shop = Shop.objects.filter(pk=shop_id, owner=request.user).first()
    if not shop:
        return fail("Магазин не найден.", 404)
    if request.method == "GET":
        product = Product.objects.filter(pk=product_id, shop=shop).first()
        return JsonResponse({"product": seller_product_data(product)}) if product else fail("Товар не найден.", 404)
    saved = save_seller_product(request, shop, product_id)
    if isinstance(saved, JsonResponse):
        return saved
    refresh_translations(saved)
    saved.refresh_from_db()
    return JsonResponse({"product": seller_product_data(saved)})


@transaction.atomic
def save_seller_product(request, shop, product_id):
    product = Product(shop=shop) if product_id is None else Product.objects.select_for_update().filter(pk=product_id, shop=shop).first()
    if product is None:
        return fail("Товар не найден.", 404)
    if "stock" in request.POST:
        stock_field = forms.IntegerField(min_value=0, max_value=1_000_000, required=False)
        try:
            stock = stock_field.clean(request.POST["stock"])
            expected = stock_field.clean(request.POST.get("stock_before", ""))
        except forms.ValidationError:
            return fail("Укажите остаток от 0 до 1 000 000.")
        if product.pk and expected != product.stock and stock != product.stock:
            return fail("Остаток изменился. Откройте товар заново и проверьте количество.", 409)
        product.stock = stock
    if "occasions_present" in request.POST:
        choices = request.POST.getlist("occasions")
        if any(choice not in Product.Occasion.values for choice in choices):
            return fail("Проверьте выбранные поводы.")
        product.occasions = [value for value in Product.Occasion.values if value in choices]
    if "colors_present" in request.POST:
        selected = set(request.POST.getlist("colors"))
        if selected - set(Product.Color.values):
            return fail("Выберите цвета из списка.")
        product.colors = [color for color in Product.Color.values if color in selected]
    source_language = request.POST.get("source_language", product.source_language)
    if source_language not in LANGUAGES:
        return fail("Выберите язык оригинала.")
    product.source_language = source_language
    manual = {}
    for language in LANGUAGES:
        if request.POST.get(f"manual_{language}") != "1" or language == source_language:
            continue
        title = request.POST.get(f"title_{language}", "").strip()
        description = request.POST.get(f"description_{language}", "").strip()
        if not 1 <= len(title) <= 100 or not 1 <= len(description) <= 1000:
            return fail("Укажите название и описание для ручного перевода.")
        manual[language] = (title, description)
    fields = request.POST
    if fields.get("category") == "flowers":
        fields = fields.copy()
        fields["category"] = Product.Category.BOUQUETS
    form = ProductForm(fields, request.FILES, instance=product)
    if not form.is_valid():
        return fail(" ".join(message for messages in form.errors.values() for message in messages))
    if not form.cleaned_data["image"] and form.cleaned_data["active"]:
        return fail("Добавьте фотографию для публикации.")
    remove_ids = request.POST.getlist("remove_photo")
    if any(not value.isascii() or not value.isdecimal() or len(value) > 18 for value in remove_ids):
        return fail("Обновите список фотографий и повторите сохранение.")
    existing = product.photos.all() if product.pk else ProductPhoto.objects.none()
    removed = existing.filter(pk__in=remove_ids)
    new_photos = request.FILES.getlist("photos")
    if existing.count() - removed.count() + len(new_photos) > 5:
        return fail("Можно добавить до пяти фотографий к обложке.")
    if sum(file.size for _, files in request.FILES.lists() for file in files) > 4_000_000:
        return fail("Размер файлов за одно сохранение должен быть не больше 4 МБ.")
    try:
        image_field = forms.ImageField()
        photos = [prepare_photo(image_field.clean(upload)) for upload in new_photos]
    except forms.ValidationError as error:
        return fail(" ".join(error.messages))
    product = form.save()
    product.translations.filter(language=source_language, manual=False).delete()
    for language, (title, description) in manual.items():
        ProductTranslation.objects.update_or_create(product=product, language=language, defaults={
            **translation_snapshot(product), "manual": True, "title": title, "description": description,
        })
    removed.delete()
    for photo in photos:
        ProductPhoto.objects.create(product=product, image=photo)
    return product


@require_POST
@never_cache
def seller_refresh_translations(request, shop_id, product_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    product = Product.objects.filter(pk=product_id, shop_id=shop_id, shop__owner=request.user).first()
    if product is None:
        return fail("Товар не найден.", 404)
    refresh_translations(product)
    return JsonResponse({"product": seller_product_data(Product.objects.get(pk=product.pk))})


@require_POST
@never_cache
def buyer_review(request, order_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    if request.user.username == REHEARSAL_BUYER_PHONE:
        return fail("Отзывы доступны после покупки у магазина.", 403)
    owned = Order.objects.filter(pk=order_id, buyer=request.user)
    if not owned.exists():
        return fail("Заказ не найден.", 404)
    if not owned.filter(status=Order.Status.DELIVERED).exists():
        return fail("Отзыв можно оставить после вручения заказа.", 409)
    rating = request.POST.get("rating")
    comment = request.POST.get("comment", "").strip()
    if rating not in {"1", "2", "3", "4", "5"} or len(comment) > 800:
        return fail("Выберите оценку от 1 до 5 и проверьте длину отзыва.")
    upload = request.FILES.get("image")
    photo = None
    if upload is not None:
        if upload.size > 4_000_000:
            return fail("Выберите фотографию размером до 4 МБ.")
        try:
            photo = prepare_photo(forms.ImageField().clean(upload))
        except forms.ValidationError:
            return fail("Не удалось открыть фотографию.")
    with transaction.atomic():
        order = owned.select_for_update().get()
        if order.status != Order.Status.DELIVERED:
            return fail("Отзыв можно оставить после вручения заказа.", 409)
        defaults = {"rating": int(rating), "comment": comment}
        if photo:
            defaults["photo_updated_at"] = timezone.now()
        elif request.POST.get("remove_photo") == "1":
            defaults["photo_updated_at"] = None
        review, _ = OrderReview.objects.update_or_create(order=order, defaults=defaults)
        if photo:
            OrderReviewPhoto.objects.update_or_create(review=review, defaults={"content": photo.read()})
        elif request.POST.get("remove_photo") == "1":
            OrderReviewPhoto.objects.filter(review=review).delete()
    return JsonResponse({"review": review_data(review)})


@require_http_methods(["GET", "HEAD"])
@never_cache
def order_bouquet_photo(request, order_id):
    if not request.user.is_authenticated:
        return fail("Фотография не найдена.", 404)
    visible = Order.objects.filter(pk=order_id).filter(Q(buyer=request.user) | seller_order_scope(request.user))
    photo = OrderBouquetPhoto.objects.filter(order__in=visible).first()
    if photo is None:
        return fail("Фотография не найдена.", 404)
    return HttpResponse(bytes(photo.content) if request.method == "GET" else b"", content_type="image/jpeg")


@require_POST
@never_cache
def seller_bouquet_photo(request, order_id):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    owned = Order.objects.filter(seller_order_scope(request.user), pk=order_id)
    if not owned.exists():
        return fail("Заказ не найден.", 404)
    upload = request.FILES.get("image")
    if not upload or upload.size > 4_000_000:
        return fail("Выберите фотографию размером до 4 МБ.")
    try:
        photo = prepare_photo(forms.ImageField().clean(upload))
    except forms.ValidationError as error:
        return fail(" ".join(error.messages))
    with transaction.atomic():
        order = owned.select_for_update(of=("self",)).select_related("shop").prefetch_related("items").first()
        if order is None:
            return fail("Заказ не найден.", 404)
        if order.status != Order.Status.PREPARING:
            return fail("Фото можно прикрепить во время сборки заказа.", 409)
        OrderBouquetPhoto.objects.update_or_create(order=order, defaults={"content": photo.read()})
        order.bouquet_photo_at = timezone.now()
        order.save(update_fields=["bouquet_photo_at"])
    return JsonResponse({"order": order_data(order, seller=True)})


FULFILLMENT_TRANSITIONS = {
    "prepare": (Order.Status.CONFIRMED, Order.Status.PREPARING, "preparing_at"),
    "dispatch": (Order.Status.PREPARING, Order.Status.OUT_FOR_DELIVERY, "dispatched_at"),
    "deliver": (Order.Status.OUT_FOR_DELIVERY, Order.Status.DELIVERED, "delivered_at"),
}


@require_POST
@never_cache
@transaction.atomic
def seller_order(request, order_id, action):
    if not request.user.is_authenticated:
        return fail("Войдите, чтобы продолжить.", 401)
    visible = Order.objects.filter(seller_order_scope(request.user), pk=order_id)
    if visible.select_for_update(of=("self",)).only("pk").first() is None:
        return fail("Заказ не найден.", 404)
    if action == "invoice":
        if expire_orders(visible) or visible.filter(status=Order.Status.EXPIRED).exists():
            return fail("Срок ожидания счёта истёк, резерв снят.", 409)
        invoice = "Зарегистрирован" if settings.PUBLIC_DEMO else text(payload(request), "invoice")
        if not 1 <= len(invoice) <= 200:
            return fail("Укажите номер счёта или ссылку на него (до 200 символов).")
        now = timezone.now()
        count = visible.filter(status=Order.Status.NEW).filter(
            Q(invoice_due_at__isnull=True) | Q(invoice_due_at__gt=now),
        ).update(status=Order.Status.INVOICED, invoice=invoice, invoiced_at=now)
    elif action == "confirm":
        count = visible.filter(status=Order.Status.INVOICED).update(
            status=Order.Status.CONFIRMED, confirmed_at=timezone.now(),
        )
    elif action in FULFILLMENT_TRANSITIONS:
        previous, target, timestamp = FULFILLMENT_TRANSITIONS[action]
        count = visible.filter(status=previous).update(status=target, **{timestamp: timezone.now()})
    elif action == "cancel":
        expire_orders(visible)
        count = finish_order(
            visible.filter(status__in=[Order.Status.NEW, Order.Status.INVOICED]), order_id, Order.Status.CANCELLED,
        )
    else:
        return fail("Действие не найдено.", 404)
    if not count:
        return fail("Статус уже изменился. Обновите список заказов.", 409)
    return JsonResponse({"order": order_data(visible.select_related("shop").prefetch_related("items").get(), seller=True)})


@require_GET
def media_asset(request, name):
    from django.http import Http404, HttpResponse
    from .models import MediaAsset

    asset = MediaAsset.objects.filter(pk=name).first()
    if not asset:
        raise Http404
    content = bytes(asset.content)
    # Serve only image signatures, regardless of uploaded filename.
    if content.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    elif content.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif content.startswith((b"GIF87a", b"GIF89a")):
        mime = "image/gif"
    elif content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        mime = "image/webp"
    else:
        raise Http404
    return HttpResponse(content, content_type=mime, headers={"Cache-Control": "public, max-age=3600"})
