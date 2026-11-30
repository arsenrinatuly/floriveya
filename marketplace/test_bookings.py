import uuid

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from .models import City, Product, Shop


@override_settings(PUBLIC_DEMO=False)
class BookingTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.buyer = users.create_user(username="buyer")
        self.seller = users.create_user(username="seller")
        city = City.objects.create(name="Астана")
        self.shop = Shop.objects.create(
            owner=self.seller, city=city, name="Цветы", delivery_days=list(range(7)),
            delivery_windows=["13:00-16:00"], delivery_fee=1500,
        )
        self.product = Product.objects.create(shop=self.shop, price=12000, stock=3)
        self.client.force_login(self.buyer)
        item = self.client.get("/api/cart/products/", {"ids": self.product.pk}).json()["products"][0]
        self.slot = next(slot["id"] for slot in item["shop"]["deliverySlots"] if slot["day"] == 21)

    def order(self, **fields):
        return self.client.post("/api/orders/", {
            "product": self.product.pk,
            "quote": {"price": 12000, "deliveryFee": 1500},
            "requestId": str(uuid.uuid4()),
            "phone": "+77001234567",
            "address": "Улица Абая, 10",
            **fields,
        }, content_type="application/json")

    def test_dated_booking_goes_directly_to_the_seller_for_manual_payment(self):
        created = self.order(deliverySlot=self.slot)
        self.assertEqual(created.status_code, 201)
        order = created.json()["order"]
        self.assertEqual(order["deliverySlot"], self.slot)
        self.assertEqual(order["status"], "new")
        self.client.force_login(self.seller)
        incoming = self.client.get("/api/seller/").json()["orders"][0]
        self.assertEqual(incoming["id"], order["id"])
        self.assertEqual(incoming["phone"], "+77001234567")
        self.assertEqual(incoming["deliverySlot"], self.slot)

        prefix = f"/api/seller/orders/{order['id']}/"
        self.assertEqual(self.client.post(prefix + "confirm/").status_code, 409)
        invoice = self.client.post(prefix + "invoice/", {"invoice": "Счёт 123"}, content_type="application/json")
        self.assertEqual(invoice.json()["order"]["status"], "invoiced")

        self.client.force_login(self.buyer)
        self.assertEqual(self.client.get("/api/orders/").json()["orders"][0]["invoice"], "Счёт 123")
        self.assertEqual(self.client.post(prefix + "confirm/").status_code, 404)
        self.client.force_login(self.seller)
        confirmed = self.client.post(prefix + "confirm/")
        self.assertEqual(confirmed.json()["order"]["status"], "confirmed")
        self.assertEqual(confirmed.json()["order"]["deliverySlot"], self.slot)
