from unittest.mock import patch
import io
import tempfile
import uuid
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone

from .models import City, Order, Product, Shop, ShopApplication, SignupConsent


class PurchaseFlowTests(TestCase):
    @patch("marketplace.product_translation.translate_texts", return_value=["Translated test product", "Translated test description"])
    def test_published_product_to_delivered_order_with_role_isolation(self, mock_translate):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        seller = users.create_user(username="+77000000001")
        outsider = users.create_user(username="+77000000002")
        shop = Shop.objects.create(owner=seller, name="Флорист", city=city)
        other_shop = Shop.objects.create(owner=outsider, name="Другой магазин", city=city)

        staff = Client()
        staff.force_login(seller)
        another = Client()
        another.force_login(outsider)
        upload = io.BytesIO()
        Image.new("RGB", (32, 32), "pink").save(upload, "PNG")
        with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
            created = staff.post(f"/api/seller/shops/{shop.pk}/products/", {
                "title": "Розы", "description": "Садовые розы", "category": "bouquets",
                "price": "17000", "active": "on",
                "image": SimpleUploadedFile("roses.png", upload.getvalue(), "image/png"),
                "photos": [SimpleUploadedFile("side.png", upload.getvalue(), "image/png")],
            })
            self.assertEqual(created.status_code, 200, created.content)
            product_id = created.json()["product"]["id"]
            photos = created.json()["product"]["photos"]
            self.assertEqual(len(photos), 1)
            self.assertContains(staff.get(f"/products/{product_id}/"), photos[0]["image"])
            self.assertTrue(Product.objects.get(pk=product_id).image.storage.exists(
                Product.objects.get(pk=product_id).image.name
            ))
        self.assertEqual(another.post(f"/api/seller/shops/{shop.pk}/products/{product_id}/").status_code, 404)
        self.assertEqual(staff.post(f"/api/seller/shops/{other_shop.pk}/products/").status_code, 404)

        buyer = Client(enforce_csrf_checks=True)
        buyer.get("/")
        registration = {"phone": "+7 700 000 00 03", "name": "Алия", "password": "flower-test-velvet-44", "acceptedTerms": True}
        self.assertEqual(buyer.post("/api/account/signup/", registration, content_type="application/json").status_code, 403)
        headers = {"HTTP_X_CSRFTOKEN": buyer.cookies["csrftoken"].value}
        self.assertEqual(buyer.post("/api/account/signup/", registration, content_type="application/json", **headers).status_code, 200)
        headers = {"HTTP_X_CSRFTOKEN": buyer.cookies["csrftoken"].value}
        catalog = buyer.get(f"/api/catalog/?city={city.pk}").json()["products"]
        self.assertEqual(catalog[0]["shop"]["name"], "Флорист")
        body = {
            "product": product_id, "phone": "+77000000003", "requestId": str(uuid.uuid4()),
            "address": "Улица Абая, 10", "price": 1,
            "recipientName": "Дана", "recipientPhone": "+7 (700) 000-00-04",
        }
        invalid = buyer.post(
            "/api/orders/", {**body, "recipientPhone": "неверный номер"}, content_type="application/json", **headers,
        )
        self.assertEqual(invalid.status_code, 400)
        order = buyer.post("/api/orders/", body, content_type="application/json", **headers)
        self.assertEqual(order.status_code, 201, order.content)
        order_id = order.json()["order"]["id"]
        self.assertEqual(order.json()["order"]["price"], 17000)
        duplicate = buyer.post("/api/orders/", body, content_type="application/json", **headers)
        self.assertEqual(duplicate.json()["order"]["id"], order_id)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(another.get("/api/orders/").json()["orders"], [])
        self.assertEqual(another.get("/api/seller/").json()["orders"], [])

        feed = f"/api/seller/shops/{shop.pk}/orders/"
        self.assertEqual(Client().get(feed).status_code, 401)
        self.assertEqual(another.get(feed).status_code, 404)
        listing = staff.get(feed)
        self.assertEqual([entry["id"] for entry in listing.json()["orders"]], [order_id])
        self.assertIn("no-store", listing["Cache-Control"])
        self.assertEqual(another.get(f"/api/seller/shops/{other_shop.pk}/orders/").json()["orders"], [])

        prefix = f"/api/seller/orders/{order_id}/"
        self.assertEqual(another.post(prefix + "confirm/").status_code, 404)
        self.assertEqual(staff.post(prefix + "confirm/").status_code, 409)
        self.assertEqual(staff.get("/api/seller/").json()["orders"][0]["phone"], "+77000000003")
        result = staff.post(prefix + "invoice/", {"invoice": "Счёт 12"}, content_type="application/json")
        self.assertEqual(result.json()["order"]["status"], "invoiced")
        self.assertEqual(staff.post(prefix + "confirm/").json()["order"]["status"], "confirmed")
        self.assertEqual(buyer.get("/api/orders/").json()["orders"][0]["status"], "confirmed")
        self.assertEqual(staff.post(prefix + "deliver/").status_code, 409)
        self.assertEqual(another.post(prefix + "prepare/").status_code, 404)
        self.assertEqual(buyer.post(prefix + "prepare/", **headers).status_code, 404)
        for action, status in (("prepare", "preparing"), ("dispatch", "delivering"), ("deliver", "delivered")):
            response = staff.post(prefix + action + "/")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["order"]["status"], status)
            self.assertEqual(staff.post(prefix + action + "/").status_code, 409)
        self.assertEqual(staff.post(prefix + "cancel/").status_code, 409)
        saved = buyer.get("/api/orders/").json()["orders"][0]
        self.assertEqual(saved["status"], "delivered")
        self.assertEqual(saved["recipientPhone"], "+77000000004")
        self.assertEqual(saved["recipientName"], "Дана")
        self.assertEqual([step["label"] for step in saved["history"]], [
            "Заказ оформлен", "Счёт выставлен", "Заказ подтверждён",
            "Магазин начал сборку", "Заказ передан в доставку", "Заказ вручён",
        ])

    def test_delivery_quote_is_confirmed_and_saved_with_the_order(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Магазин")
        product = Product.objects.create(shop=shop, title="Пионы", category="bouquets", price=12000)
        seller, buyer = Client(), Client()
        seller.force_login(owner)
        buyer.force_login(users.create_user(username="+77000000002"))
        delivery = f"/api/seller/shops/{shop.pk}/delivery/"
        settings = {"deliveryFee": 1500, "deliveryTerms": "Время согласует магазин."}
        self.assertEqual(buyer.post(delivery, settings, content_type="application/json").status_code, 404)
        self.assertEqual(seller.post(delivery, {**settings, "deliveryFee": -1}, content_type="application/json").status_code, 400)
        self.assertEqual(seller.post(delivery, settings, content_type="application/json").status_code, 200)

        purchase = {
            "product": product.pk, "address": "Улица Абая, 10", "phone": "+77000000002",
            "requestId": str(uuid.uuid4()),
        }
        self.assertEqual(buyer.post("/api/orders/", purchase, content_type="application/json").status_code, 409)
        purchase["quote"] = {"price": 12000, "deliveryFee": 0}
        self.assertEqual(buyer.post("/api/orders/", purchase, content_type="application/json").status_code, 409)
        purchase["quote"]["deliveryFee"] = 1500
        response = buyer.post("/api/orders/", purchase, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["order"]["total"], 13500)
        self.assertEqual(seller.post(delivery, {"deliveryFee": 0}, content_type="application/json").status_code, 200)
        old_order = buyer.post("/api/orders/", purchase, content_type="application/json").json()["order"]
        self.assertEqual(old_order["total"], 13500)
        self.assertEqual(old_order["deliveryTerms"], settings["deliveryTerms"])
        self.assertEqual(seller.get("/api/seller/").json()["orders"][0]["total"], 13500)
        catalog = buyer.get(f"/api/catalog/?city={city.pk}").json()
        self.assertEqual(catalog["products"][0]["shop"]["deliveryFee"], 0)

    def test_cart_has_one_shop_and_preserves_item_prices_and_quantities(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Цветочная", delivery_fee=1500)
        other = Shop.objects.create(owner=owner, city=city, name="Кондитерская")
        roses = Product.objects.create(shop=shop, title="Букет", category="bouquets", price=9000)
        sweets = Product.objects.create(shop=shop, title="Шоколад", category="sweets", price=2500)
        elsewhere = Product.objects.create(shop=other, title="Конфеты", category="sweets", price=1000)
        hidden = Product.objects.create(shop=shop, title="Открытка", category="gifts", price=500, active=False)
        buyer, seller = Client(), Client()
        buyer.force_login(users.create_user(username="+77000000002"))
        seller.force_login(owner)
        catalog = buyer.get("/api/cart/products/", {"ids": f"{roses.pk},{hidden.pk}"}).json()
        self.assertEqual([item["id"] for item in catalog["products"]], [roses.pk])

        items = [{"product": roses.pk, "quantity": 1}, {"product": sweets.pk, "quantity": 2}]
        purchase = {
            "items": items, "address": "Улица Абая, 10", "phone": "+77000000002",
            "requestId": str(uuid.uuid4()),
            "quote": {"price": 14000, "deliveryFee": 1500, "items": [
                {**items[0], "unitPrice": 9000}, {**items[1], "unitPrice": 2500},
            ]},
        }
        for product_id, status in [(elsewhere.pk, 400), (hidden.pk, 409), (roses.pk, 400)]:
            response = buyer.post(
                "/api/orders/", {**purchase, "items": [items[0], {"product": product_id, "quantity": 2}]},
                content_type="application/json",
            )
            self.assertEqual(response.status_code, status)
        sweets.price = 3000
        sweets.save(update_fields=["price"])
        self.assertEqual(buyer.post("/api/orders/", purchase, content_type="application/json").status_code, 409)
        purchase["quote"]["items"][1]["unitPrice"] = 3000
        purchase["quote"]["price"] = 15000
        response = buyer.post("/api/orders/", purchase, content_type="application/json")
        self.assertEqual(response.status_code, 201)
        order = response.json()["order"]
        self.assertEqual(order["total"], 16500)
        self.assertEqual([item["quantity"] for item in order["items"]], [1, 2])
        self.assertEqual(buyer.post("/api/orders/", purchase, content_type="application/json").json()["order"]["id"], order["id"])
        sweets.price = 4000
        sweets.save(update_fields=["price"])
        feed = seller.get(f"/api/seller/shops/{shop.pk}/orders/").json()["orders"]
        self.assertEqual(feed[0]["items"][1]["unitPrice"], 3000)
        self.assertEqual(Order.objects.count(), 1)

    def test_reservation_is_released_once_for_either_cancellation_path(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Флорист")
        product = Product.objects.create(shop=shop, title="Букет", category="bouquets", price=9000, stock=1)
        buyer, seller = Client(), Client()
        buyer.force_login(users.create_user(username="+77000000002"))
        seller.force_login(owner)
        purchase = {
            "product": product.pk, "address": "Улица Абая, 10", "phone": "+77000000002",
            "requestId": str(uuid.uuid4()),
        }

        def order():
            return buyer.post("/api/orders/", purchase, content_type="application/json")

        for by_seller in (False, True):
            response = order()
            self.assertEqual(response.status_code, 201)
            created = response.json()["order"]
            self.assertEqual(order().json()["order"]["id"], created["id"])
            product.refresh_from_db()
            self.assertEqual(product.stock, 0)
            stock_page = buyer.get("/api/cart/products/", {"ids": product.pk}).json()["products"][0]
            self.assertEqual(stock_page["stock"], 0)
            purchase["requestId"] = str(uuid.uuid4())
            self.assertEqual(order().status_code, 409)
            if by_seller:
                prefix = f"/api/seller/orders/{created['id']}/"
                self.assertEqual(seller.post(prefix + "invoice/", {"invoice": "Счёт"}, content_type="application/json").status_code, 200)
                self.assertEqual(seller.post(prefix + "cancel/").status_code, 200)
                self.assertEqual(seller.post(prefix + "cancel/").status_code, 409)
            else:
                cancel = f"/api/orders/{created['id']}/cancel/"
                self.assertEqual(buyer.post(cancel).status_code, 200)
                self.assertEqual(buyer.post(cancel).status_code, 409)
            product.refresh_from_db()
            self.assertEqual(product.stock, 1)

    def test_expired_reservation_returns_stock_and_only_uninvoiced_orders_expire(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Флорист")
        product = Product.objects.create(shop=shop, title="Букет", category="bouquets", price=9000, stock=1)
        buyer, seller = Client(), Client()
        buyer.force_login(users.create_user(username="+77000000002"))
        seller.force_login(owner)

        def place():
            response = buyer.post("/api/orders/", {
                "product": product.pk, "address": "Улица Абая, 10", "phone": "+77000000002",
                "requestId": str(uuid.uuid4()),
            }, content_type="application/json")
            self.assertEqual(response.status_code, 201)
            return response.json()["order"]

        first = place()
        self.assertIsNotNone(first["invoiceDueAt"])
        past = timezone.now() - timedelta(seconds=1)
        Order.objects.filter(pk=first["id"]).update(invoice_due_at=past)
        products = buyer.get("/api/cart/products/", {"ids": product.pk}).json()["products"]
        self.assertEqual(products[0]["stock"], 1)
        blocked = seller.post(
            f"/api/seller/orders/{first['id']}/invoice/", {"invoice": "Счёт"}, content_type="application/json",
        )
        self.assertEqual(blocked.status_code, 409)
        first_order = buyer.get("/api/orders/").json()["orders"][0]
        self.assertEqual(first_order["status"], "expired")
        self.assertEqual(first_order["history"][-1]["label"], "Срок ожидания счёта истёк")

        second = place()
        self.assertEqual(seller.post(
            f"/api/seller/orders/{second['id']}/invoice/", {"invoice": "Счёт"}, content_type="application/json",
        ).status_code, 200)
        Order.objects.filter(pk=second["id"]).update(invoice_due_at=past)
        orders = buyer.get("/api/orders/").json()["orders"]
        self.assertEqual(orders[0]["status"], "invoiced")
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)

    def test_catalog_filters_and_sorts_on_the_server(self):
        city = City.objects.create(name="Алматы")
        owner = get_user_model().objects.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, name="Цветочная", city=city)
        for title, price, stock in (("Розы", 9000, 3), ("Пионы", 8000, 0), ("Тюльпаны", 7000, None), ("Лилии", 11000, 1)):
            Product.objects.create(shop=shop, title=title, category="bouquets", price=price, stock=stock)
        response = self.client.get("/api/catalog/", {
            "city": city.pk, "available": "1", "max_price": 10000, "sort": "price_asc",
        })
        self.assertEqual([product["title"] for product in response.json()["products"]], ["Тюльпаны", "Розы"])

    def test_delivery_window_and_postcard_are_saved_for_the_seller(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Магазин")
        product = Product.objects.create(shop=shop, title="Пионы", category="bouquets", price=12000)
        seller, buyer = Client(), Client()
        seller.force_login(owner)
        buyer.force_login(users.create_user(username="+77000000002"))
        schedule = {"deliveryFee": 0, "deliveryDays": list(range(7)), "deliveryWindows": ["13:00-16:00"]}
        response = seller.post(f"/api/seller/shops/{shop.pk}/delivery/", schedule, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        quote = buyer.get("/api/cart/products/", {"ids": product.pk}).json()["products"][0]
        slot = next(slot for slot in quote["shop"]["deliverySlots"] if slot["day"] == 1)
        listing = buyer.get("/api/catalog/", {"city": city.pk, "when": "tomorrow"}).json()
        self.assertEqual([item["id"] for item in listing["products"]], [product.pk])
        payload = {
            "product": product.pk, "phone": "+77000000002", "address": "Улица Абая, 10",
            "requestId": str(uuid.uuid4()), "deliverySlot": "2020-01-01:13:00-16:00", "postcard": "С днём рождения!",
            "quote": {"price": 12000, "deliveryFee": 0},
        }
        self.assertEqual(buyer.post("/api/orders/", payload, content_type="application/json").status_code, 409)
        payload["deliverySlot"] = slot["id"]
        order = buyer.post("/api/orders/", payload, content_type="application/json")
        self.assertEqual(order.status_code, 201)
        receipt = seller.get("/api/seller/").json()["orders"][0]
        self.assertEqual(receipt["deliverySlot"], slot["id"])
        self.assertEqual(receipt["postcard"], "С днём рождения!")

    def test_order_photo_is_private_and_only_the_seller_can_upload_it(self):
        users = get_user_model().objects
        seller, buyer, outsider = [users.create_user(username=f"+7700000000{index}") for index in range(1, 4)]
        city = City.objects.create(name="Алматы")
        shop = Shop.objects.create(owner=seller, city=city, name="Флорист")
        product = Product.objects.create(shop=shop, title="Букет", category="bouquets", price=9000)
        order = Order.objects.create(
            buyer=buyer, shop=shop, product=product, title=product.title, city=city.name, price=product.price,
            request_id=uuid.uuid4(), phone=buyer.username, address="Улица Абая, 10", status=Order.Status.CONFIRMED,
        )
        owner, customer, stranger = Client(), Client(), Client()
        for client, account in ((owner, seller), (customer, buyer), (stranger, outsider)):
            client.force_login(account)
        source = io.BytesIO()
        Image.new("RGB", (40, 40), "pink").save(source, "PNG")

        def upload(client):
            return client.post(f"/api/seller/orders/{order.pk}/bouquet-photo/", {
                "image": SimpleUploadedFile("bouquet.png", source.getvalue(), "image/png"),
            })

        self.assertEqual(upload(owner).status_code, 409)
        self.assertEqual(owner.post(f"/api/seller/orders/{order.pk}/prepare/").status_code, 200)
        self.assertEqual(upload(customer).status_code, 404)
        self.assertEqual(upload(stranger).status_code, 404)
        attached = upload(owner)
        self.assertEqual(attached.status_code, 200)
        image_url = attached.json()["order"]["bouquetPhoto"]
        self.assertEqual(Client().get(image_url).status_code, 404)
        self.assertEqual(stranger.get(image_url).status_code, 404)
        asset = customer.get(image_url)
        self.assertEqual(asset.status_code, 200)
        self.assertEqual(asset["Content-Type"], "image/jpeg")
        self.assertIn("no-store", asset["Cache-Control"])
        self.assertEqual(owner.get(image_url).status_code, 200)
        self.assertEqual(customer.get("/api/orders/").json()["orders"][0]["bouquetPhoto"], image_url)
        self.assertEqual(owner.post(f"/api/seller/orders/{order.pk}/dispatch/").status_code, 200)
        self.assertEqual(upload(owner).status_code, 409)

    def test_occasion_filter_composes_with_category_and_city(self):
        owner = get_user_model().objects.create_user(username="+77000000001")
        city = City.objects.create(name="Алматы")
        shop = Shop.objects.create(owner=owner, city=city, name="Флорист")
        roses = Product.objects.create(shop=shop, title="Розы", category="bouquets", price=9000, occasions=["birthday"])
        Product.objects.create(shop=shop, title="Тюльпаны", category="bouquets", price=8500, occasions=["thanks"])
        response = self.client.get("/api/catalog/", {"city": city.pk, "category": "bouquets", "occasion": "birthday"})
        self.assertEqual([product["id"] for product in response.json()["products"]], [roses.pk])

    def test_public_pages_and_catalog_only_show_published_products(self):
        user = get_user_model().objects.create_user(username="+77000000001")
        city = City.objects.create(name="Алматы")
        shop = Shop.objects.create(owner=user, name="Мята и пион", city=city)
        visible = Product.objects.create(
            shop=shop, title="Розовое письмо", description="Пионы", price=15000,
            category="bouquets", model_url="https://example.com/pink.glb",
        )
        hidden = Product.objects.create(
            shop=shop, title="Скрытый букет", description="Розы", price=12000,
            category="bouquets", active=False,
        )
        listing = "/api/catalog/"
        with self.assertNumQueries(3):
            result = self.client.get(listing, {"city": city.pk, "q": "Мята"})
        self.assertEqual([item["id"] for item in result.json()["products"]], [visible.pk])
        self.assertEqual(self.client.get(listing, {"city": city.pk, "q": "Розы"}).json()["products"], [])
        self.assertNotContains(self.client.get(f"/products/{visible.pk}/"), "https://example.com/pink.glb")
        self.assertEqual(self.client.get(f"/products/{hidden.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/shops/{shop.pk}/").context["page_data"]["products"][0]["title"], visible.title)
        self.assertContains(self.client.get(f"/cities/{city.pk}/"), "Алматы")
        shop.active = False
        shop.save(update_fields=["active"])
        self.assertEqual(self.client.get(f"/shops/{shop.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/products/{visible.pk}/").status_code, 404)


class CityDirectoryTests(TestCase):
    def test_import_is_idempotent_and_preserves_city_links(self):
        existing = City.objects.create(name="Алматы")
        for _ in range(2):
            call_command("load_cities", stdout=io.StringIO())
        self.assertEqual(City.objects.count(), 90)
        self.assertEqual(City.objects.get(kato_code="750000000").pk, existing.pk)
        kosshy = City.objects.get(name="Косшы")
        self.assertEqual(kosshy.name_kk, "Қосшы")
        self.assertEqual(kosshy.region, "Акмолинская область")
        cities = self.client.get("/api/bootstrap/").json()["cities"]
        data = next(city for city in cities if city["id"] == kosshy.pk)
        self.assertEqual(data["name_kk"], "Қосшы")
        self.assertFalse(data["has_offers"])


class AccountTests(TestCase):
    def test_signup_requires_consent_and_returns_field_errors(self):
        credentials = {"phone": "777123456789", "name": "Алия", "password": "1234"}
        response = self.client.post("/api/account/signup/", credentials, content_type="application/json")
        self.assertIn("phone", response.json()["fields"])
        credentials["phone"] = "+77000000001"
        self.assertEqual(self.client.post("/api/account/signup/", credentials, content_type="application/json").status_code, 400)
        credentials["acceptedTerms"] = True
        response = self.client.post("/api/account/signup/", credentials, content_type="application/json")
        self.assertIn("password", response.json()["fields"])
        credentials["password"] = "Warm-peony-9341!"
        self.assertEqual(self.client.post("/api/account/signup/", credentials, content_type="application/json").status_code, 200)
        self.assertEqual(SignupConsent.objects.get().revision, "2026-11-29")
        for path, title in (("/terms/", "Пользовательское соглашение"), ("/privacy/", "Политика конфиденциальности")):
            self.assertContains(self.client.get(path), title)

    def test_registration_and_password_change_keep_only_current_session(self):
        original = "Garden-ivory-6027!"
        changed = "Warm-peony-9341!"
        phone = "+77000000001"
        customer, other = Client(), Client()
        created = customer.post(
            "/api/account/signup/", {"phone": phone, "name": "Алия", "password": original, "acceptedTerms": True},
            content_type="application/json",
        )
        self.assertEqual(created.status_code, 200)
        credentials = {"phone": phone, "password": original}
        self.assertEqual(other.post("/api/account/login/", credentials, content_type="application/json").status_code, 200)
        self.assertEqual(customer.post(
            "/api/account/password/", {"currentPassword": "ошибка", "password": changed}, content_type="application/json",
        ).status_code, 400)
        self.assertEqual(customer.post(
            "/api/account/password/", {"currentPassword": original, "password": changed}, content_type="application/json",
        ).status_code, 200)
        self.assertIsNotNone(customer.get("/api/bootstrap/").json()["user"])
        self.assertIsNone(other.get("/api/bootstrap/").json()["user"])
        self.assertEqual(other.post("/api/account/login/", credentials, content_type="application/json").status_code, 401)
        self.assertEqual(other.post(
            "/api/account/login/", {**credentials, "password": changed}, content_type="application/json",
        ).status_code, 200)

    @override_settings(AUTH_TRUST_FORWARDED_FOR=False)
    def test_limits_apply_across_clients_and_reset_when_window_expires(self):
        first, second = Client(), Client()
        with patch.dict("marketplace.auth_limits.LIMITS", {"login": (60, 2, 10)}):
            with patch("marketplace.auth_limits.time", return_value=1210):
                for phone, address in (("+77000000001", "198.51.100.1"), ("+77000000002", "198.51.100.2")):
                    response = first.post(
                        "/api/account/login/", {"phone": phone, "password": "неверный"},
                        content_type="application/json", HTTP_X_FORWARDED_FOR=address,
                    )
                    self.assertEqual(response.status_code, 401)
                response = second.post(
                    "/api/account/login/", {"phone": "+77000000003", "password": "неверный"}, content_type="application/json",
                )
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response["Retry-After"], "50")
            with patch("marketplace.auth_limits.time", return_value=1261):
                self.assertEqual(second.post(
                    "/api/account/login/", {"phone": "+77000000003", "password": "неверный"}, content_type="application/json",
                ).status_code, 401)

    @override_settings(PUBLIC_DEMO=True)
    def test_public_signup_uses_a_personal_test_order_history(self):
        demo_owner = get_user_model().objects.create_user(username="+77000000002")
        city = City.objects.create(name="Алматы")
        shop = Shop.objects.create(owner=demo_owner, name="Цветочная", city=city)
        product = Product.objects.create(shop=shop, title="Букет", category="bouquets", price=9000)
        buyer, stranger = Client(), Client()
        body = {"name": "Алия", "phone": "+77000000003", "password": "Flower-2026-A", "acceptedTerms": True}
        response = buyer.post("/api/account/signup/", body, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["user"]["sharedTestAccount"])
        self.assertEqual(stranger.post(
            "/api/account/signup/", {**body, "phone": "+77000000001"}, content_type="application/json",
        ).status_code, 409)
        self.assertEqual(stranger.post(
            "/api/account/signup/", {**body, "phone": "+77000000004"}, content_type="application/json",
        ).status_code, 200)
        purchase = buyer.post("/api/orders/", {
            "product": product.pk, "requestId": str(uuid.uuid4()), "address": "Адрес из запроса",
            "note": "Комментарий из запроса", "recipientName": "Получатель из запроса",
        }, content_type="application/json")
        self.assertEqual(purchase.status_code, 201)
        snapshot = purchase.json()["order"]
        self.assertEqual(snapshot["address"], "")
        self.assertEqual(snapshot["note"], "")
        self.assertEqual(snapshot["recipientName"], "")
        self.assertEqual(stranger.get("/api/orders/").json()["orders"], [])
        self.assertEqual(buyer.post(
            "/api/account/password/", {"currentPassword": body["password"], "password": "Flower-2026-B"},
            content_type="application/json",
        ).status_code, 200)

    @override_settings(PUBLIC_DEMO=True)
    def test_public_test_password_is_read_only(self):
        user = get_user_model().objects.create_user(username="+77000000001", password="Flower-2026-A")
        self.client.force_login(user)
        self.assertEqual(self.client.post(
            "/api/account/password/", {"currentPassword": "Flower-2026-A", "password": "Flower-2026-B"},
            content_type="application/json",
        ).status_code, 403)

    def test_admin_login_uses_the_limits_too(self):
        client = Client()
        self.assertEqual(client.get("/admin/login/?next=/admin/").status_code, 200)
        with patch.dict("marketplace.auth_limits.LIMITS", {"admin": (900, 10, 1)}):
            with patch("marketplace.auth_limits.time", return_value=1210):
                self.assertEqual(client.post("/admin/login/", {"username": "staff", "password": "неверный"}).status_code, 200)
                self.assertEqual(client.post("/admin/login/", {"username": "staff", "password": "неверный"}).status_code, 429)


class ShopApplicationTests(TestCase):
    def test_application_review_enables_the_seller_cabinet(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        outsider = users.create_user(username="+77000000002")
        admin_user = users.create_superuser(username="operator", password="Test-Admin-2026!")
        applicant, another, staff = Client(), Client(), Client()
        applicant.force_login(owner)
        another.force_login(outsider)
        staff.force_login(admin_user)
        application_url = "/api/seller/application/"
        changelist = "/admin/marketplace/shopapplication/"
        application_body = {"name": "Мята", "city": city.pk}

        self.assertEqual(applicant.get("/api/seller/").status_code, 403)
        first = applicant.post(application_url, application_body, content_type="application/json")
        self.assertEqual(first.status_code, 201)
        identifier = first.json()["application"]["id"]
        self.assertEqual(applicant.post(application_url, application_body, content_type="application/json").json()["application"]["id"], identifier)
        self.assertIsNone(another.get(application_url).json()["application"])
        self.assertEqual(staff.post(changelist, {"action": "reject", "_selected_action": identifier}).status_code, 302)
        self.assertEqual(applicant.get(application_url).json()["application"]["status"], "rejected")

        second = applicant.post(application_url, application_body, content_type="application/json")
        self.assertEqual(second.status_code, 201)
        second_id = second.json()["application"]["id"]
        self.assertEqual(another.post(changelist, {"action": "approve", "_selected_action": second_id}).status_code, 302)
        self.assertFalse(Shop.objects.exists())
        for _ in range(2):
            self.assertEqual(staff.post(changelist, {"action": "approve", "_selected_action": second_id}).status_code, 302)
        result = applicant.get(application_url).json()
        self.assertEqual(result["application"]["status"], "approved")
        self.assertTrue(result["user"]["seller"])
        self.assertEqual(Shop.objects.count(), 1)
        self.assertEqual(ShopApplication.objects.get(pk=second_id).shop.owner, owner)
        self.assertEqual(applicant.get("/api/seller/").status_code, 200)


class StockRaceTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_buyers_cannot_order_the_last_unit(self):
        users = get_user_model().objects
        city = City.objects.create(name="Алматы")
        owner = users.create_user(username="+77000000001")
        shop = Shop.objects.create(owner=owner, city=city, name="Флорист")
        product = Product.objects.create(shop=shop, title="Последний букет", category="bouquets", price=9000, stock=1)
        buyers = []
        for phone in ("+77000000002", "+77000000003"):
            buyer = Client()
            buyer.force_login(users.create_user(username=phone))
            buyers.append(buyer)
        start = Barrier(len(buyers), timeout=10)

        def place(buyer):
            try:
                start.wait()
                return buyer.post("/api/orders/", {
                    "product": product.pk, "address": "Улица Абая, 10", "phone": "+77000000002",
                    "requestId": str(uuid.uuid4()),
                }, content_type="application/json").status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(buyers)) as pool:
            self.assertEqual(sorted(pool.map(place, buyers)), [201, 409])
        product.refresh_from_db()
        self.assertEqual(product.stock, 0)
        self.assertEqual(Order.objects.count(), 1)
