import io
import json
import uuid
from datetime import timedelta

from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import City, Order, OrderReview, Product, Shop


@override_settings(PUBLIC_DEMO=False)
class OrderImprovementsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.owner = User.objects.create_user(username="owner")
        self.buyer = User.objects.create_user(username="buyer")
        self.unrelated = User.objects.create_user(username="unrelated")
        self.city = City.objects.create(name="Алматы")
        self.chosen_date = timezone.localdate() + timedelta(days=21)
        self.shop = Shop.objects.create(
            city=self.city, owner=self.owner, name="Цветы", delivery_days=[self.chosen_date.weekday()],
            delivery_windows=["13:00-16:00"],
        )
        self.item = Product.objects.create(shop=self.shop, category="bouquets", price=4500, title="Букет")
        self.order = Order.objects.create(
            request_id=uuid.uuid4(), buyer=self.buyer, shop=self.shop, product=self.item,
            title=self.item.title, city=self.city.name, price=4500, phone="+77001234567",
            invoice_due_at=timezone.now() + timedelta(hours=2),
        )

    def feed(self, user):
        self.client.force_login(user)
        return self.client.get("/api/notifications/").json()

    def test_reminder_read_cursor_and_buyer_status_events_are_role_scoped(self):
        Order.objects.filter(pk=self.order.pk).update(created_at=timezone.now() - timedelta(minutes=35))
        self.assertEqual(self.feed(self.unrelated)["items"], [])
        self.assertEqual(self.feed(self.buyer)["items"], [])
        seller_feed = self.feed(self.owner)
        self.assertEqual([item["label"] for item in seller_feed["items"]], ["Пора выставить счёт", "Новый заказ"])
        self.assertTrue(all(entry["unread"] and entry["seller"] for entry in seller_feed["items"]))
        self.assertEqual(self.client.post("/api/notifications/", {"through": seller_feed["observedAt"]}).status_code, 200)
        self.assertTrue(all(not item["unread"] for item in self.feed(self.owner)["items"]))
        self.assertEqual(self.client.post(f"/api/seller/orders/{self.order.pk}/invoice/", {
            "invoice": "123",
        }, content_type="application/json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/seller/orders/{self.order.pk}/confirm/").status_code, 200)
        self.assertEqual([item["label"] for item in self.feed(self.owner)["items"]], ["Новый заказ"])
        buyer_feed = self.feed(self.buyer)
        self.assertEqual([item["label"] for item in buyer_feed["items"]], [
            "Магазин подтвердил оплату", "Магазин выставил счёт",
        ])
        self.assertEqual(self.client.get("/api/orders/").json()["orders"][0]["invoicePhone"], self.order.phone)

    def test_catalog_date_matches_shop_schedule_and_serializes_selected_slot(self):
        query = {"city": self.city.pk, "delivery_date": self.chosen_date.isoformat()}
        result = self.client.get("/api/catalog/", query).json()["products"]
        self.assertEqual([product["id"] for product in result], [self.item.pk])
        self.assertEqual(result[0]["shop"]["deliverySlots"][0]["day"], 21)
        self.assertEqual(result[0]["shop"]["deliverySlots"][0]["date"], query["delivery_date"])
        self.assertEqual(self.client.get("/api/catalog/", {
            **query, "delivery_date": (self.chosen_date + timedelta(days=1)).isoformat(),
        }).json()["products"], [])
        self.assertEqual(self.client.get("/api/catalog/", {**query, "delivery_date": "2000-01-01"}).status_code, 400)

    def test_delivered_order_owner_can_review_and_publish_one_photo(self):
        endpoint = f"/api/orders/{self.order.pk}/review/"
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(endpoint, {"rating": 5}).status_code, 409)
        Order.objects.filter(pk=self.order.pk).update(status=Order.Status.DELIVERED, delivered_at=timezone.now())
        self.client.force_login(self.unrelated)
        self.assertEqual(self.client.post(endpoint, {"rating": 5}).status_code, 404)
        self.client.force_login(self.buyer)
        self.assertEqual(self.client.post(endpoint, {"rating": 0}).status_code, 400)
        image = io.BytesIO()
        Image.new("RGB", (40, 40), "#dd7799").save(image, "PNG")
        saved = self.client.post(endpoint, {
            "rating": 5, "comment": "Красивые цветы",
            "image": SimpleUploadedFile("bouquet.png", image.getvalue(), "image/png"),
        }).json()["review"]
        self.assertEqual(self.client.get("/api/orders/").json()["orders"][0]["review"], saved)
        self.client.logout()
        profile = self.client.get(f"/shops/{self.shop.pk}/").context["page_data"]
        self.assertEqual(profile["reviews"], {"count": 1, "average": 5, "items": [saved]})
        self.assertNotIn(self.order.phone, json.dumps(profile))
        self.assertEqual(self.client.get(saved["photo"]).headers["Content-Type"], "image/jpeg")
        self.client.force_login(self.buyer)
        updated = self.client.post(endpoint, {"rating": 4, "remove_photo": "1"}).json()["review"]
        self.assertEqual((updated["id"], updated["rating"], updated["photo"]), (saved["id"], 4, ""))
        self.assertEqual(OrderReview.objects.count(), 1)
        self.assertEqual(self.client.get(saved["photo"]).status_code, 404)
