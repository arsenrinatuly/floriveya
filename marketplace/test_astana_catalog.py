from io import StringIO
from tempfile import TemporaryDirectory
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from .models import City, Product
from .sandbox import TEST_SELLER_PHONE


@override_settings(PUBLIC_DEMO=False)
class AstanaCatalogTests(TestCase):
    def test_imported_bouquet_uses_normal_cart_and_shop_order_flow(self):
        city = City.objects.create(name="Астана")
        users = get_user_model().objects
        demo_owner = users.create_user(username=TEST_SELLER_PHONE, first_name="Демо-продавец")
        demo_shop = demo_owner.shop_set.create(city=city, name="Мята и пион")
        demo_item = demo_shop.product_set.create(
            title="Нежный комплимент", category=Product.Category.BOUQUETS, price=21900,
        )
        with TemporaryDirectory() as media_root, self.settings(MEDIA_ROOT=media_root):
            call_command("publish_astana_catalog", stdout=StringIO())
            call_command("publish_astana_catalog", stdout=StringIO())
            cards = self.client.get("/api/catalog/", {"city": city.pk}).json()["products"]
            self.assertEqual(len(cards), 5)
            self.assertTrue(all(card["shop"]["logo"].startswith("/media/shops/astana-") for card in cards))
            self.assertEqual(len({card["shop"]["logo"] for card in cards}), 5)
            product = Product.objects.get(pk=cards[0]["id"])
            self.assertEqual((product.shop.name, product.price), ("Tigo Flowers", 23000))
            self.assertTrue(product.image.storage.exists(product.image.name))
            self.assertEqual(self.client.get(f"/products/{demo_item.pk}/").status_code, 404)

        cart = self.client.get("/api/cart/products/", {"ids": product.pk}).json()["products"]
        self.assertFalse(cart[0]["shop"]["invoiceReady"])
        buyer = users.create_user(username="buyer")
        self.client.force_login(buyer)
        response = self.client.post("/api/orders/", {
            "items": [{"product": product.pk, "quantity": 1}],
            "quote": {
                "price": product.price, "deliveryFee": None,
                "items": [{"product": product.pk, "quantity": 1, "unitPrice": product.price}],
            },
            "phone": "+77011234567", "address": "ул. Достык, 10", "requestId": str(uuid4()),
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        order = response.json()["order"]
        self.assertEqual((order["shop"]["id"], order["status"]), (product.shop_id, "new"))

        other_shop = Product.objects.get(pk=cards[1]["id"]).shop
        other_seller = users.create_user(username="other-seller")
        other_shop.owner = other_seller
        other_shop.save(update_fields=["owner"])
        self.client.force_login(other_seller)
        self.assertEqual(self.client.get("/api/seller/").json()["orders"], [])
        self.assertEqual(self.client.post(f"/api/seller/orders/{order['id']}/confirm/").status_code, 404)

        seller = users.create_user(username="connected-seller")
        product.shop.owner = seller
        product.shop.save(update_fields=["owner"])
        self.client.force_login(seller)
        self.assertEqual(self.client.get("/api/seller/").json()["orders"][0]["phone"], "+77011234567")
        invoiced = self.client.post(f"/api/seller/orders/{order['id']}/invoice/", {
            "invoice": "Счёт 123",
        }, content_type="application/json")
        self.assertEqual(invoiced.json()["order"]["status"], "invoiced")
        confirmed = self.client.post(f"/api/seller/orders/{order['id']}/confirm/")
        self.assertEqual(confirmed.json()["order"]["status"], "confirmed")

    def test_rehearsal_accounts_can_process_only_rehearsal_orders(self):
        from pathlib import Path

        from .models import Order
        from .sandbox import REHEARSAL_BUYER_PHONE, REHEARSAL_SELLERS

        city = City.objects.create(name="Астана")
        users = get_user_model().objects
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            call_command("publish_astana_catalog", stdout=StringIO())
            path = Path(directory) / "access.md"
            call_command("create_astana_rehearsal_accounts", credentials_file=path, stdout=StringIO())
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("Tigo Flowers", path.read_text())

        item = Product.objects.get(shop__city=city, shop__name="Tigo Flowers")
        item.stock = 1
        item.save(update_fields=["stock"])
        buyer = users.create_user(username="customer")
        rehearsal_buyer = users.get(username=REHEARSAL_BUYER_PHONE)
        real_order = Order.objects.create(
            request_id=uuid4(), buyer=buyer, shop=item.shop, product=item,
            title=item.title, city=city.name, price=item.price, phone="+77011234567",
        )
        self.client.force_login(rehearsal_buyer)
        response = self.client.post("/api/orders/", {
            "product": item.pk, "phone": rehearsal_buyer.username, "address": "Адрес для показа",
            "requestId": str(uuid4()),
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        order_id = response.json()["order"]["id"]
        item.refresh_from_db()
        self.assertEqual(item.stock, 1)
        seller = users.get(username=REHEARSAL_SELLERS["tigo_flowers_astana"])
        self.client.force_login(seller)
        self.assertEqual([order["id"] for order in self.client.get("/api/seller/").json()["orders"]], [order_id])
        self.assertEqual([event["order"] for event in self.client.get("/api/notifications/").json()["items"]], [order_id])
        self.assertEqual(self.client.post(f"/api/seller/orders/{real_order.pk}/invoice/").status_code, 404)
        self.assertEqual(self.client.post(f"/api/seller/orders/{order_id}/invoice/", {
            "invoice": "PREVIEW-01",
        }, content_type="application/json").status_code, 200)

        item.shop.owner = users.create_user(username="real-seller")
        item.shop.save(update_fields=["owner"])
        self.client.force_login(item.shop.owner)
        self.assertEqual(
            [order["id"] for order in self.client.get("/api/seller/").json()["orders"]], [str(real_order.pk)],
        )
