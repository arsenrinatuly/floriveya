from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import City, Product, Shop


class StorefrontAttributesTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user(username="florist")
        self.other = users.create_user(username="customer")
        self.city = City.objects.create(name="Алматы")
        self.shop = Shop.objects.create(owner=self.owner, city=self.city, name="Магазин")
        self.white = Product.objects.create(
            shop=self.shop, title="Белый букет", description="Сборный букет",
            category="bouquets", price=10000, colors=["white", "pink"], image="white.jpg",
        )
        Product.objects.create(
            shop=self.shop, title="Красный букет", category="bouquets", price=9000, colors=["red"],
        )

    @patch("marketplace.views.refresh_translations")
    def test_colors_saved_by_seller_and_filter_with_category(self, refresh):
        api = "/api/catalog/"
        query = {"city": self.city.pk, "category": "bouquets", "color": "white", "max_price": "12000"}
        products = self.client.get(api, query).json()["products"]
        self.assertEqual([product["id"] for product in products], [self.white.pk])
        self.assertEqual(self.client.get(api, {**query, "color": "bogus"}).status_code, 400)

        self.client.force_login(self.owner)
        response = self.client.post(f"/api/seller/shops/{self.shop.pk}/products/{self.white.pk}/", {
            "title": self.white.title, "description": self.white.description,
            "category": self.white.category, "price": self.white.price, "active": "on",
            "colors_present": "1", "colors": ["cream", "pink", "pink"],
        })
        self.assertEqual(response.json()["product"]["colors"], ["cream", "pink"])
        self.assertEqual(self.client.get(api, query).json()["products"], [])

    def test_old_flower_category_links_open_the_bouquet_selection(self):
        self.assertNotIn("flowers", {item["id"] for item in self.client.get("/api/bootstrap/").json()["categories"]})
        query = {"city": self.city.pk}
        old_path = self.client.get("/api/catalog/", {**query, "category": "flowers"}).json()
        bouquet_path = self.client.get("/api/catalog/", {**query, "category": "bouquets"}).json()
        self.assertEqual(old_path, bouquet_path)
        self.assertIn(self.white.pk, [item["id"] for item in bouquet_path["products"]])

    def test_social_links_owner_only_validated_and_exposed_on_shop_page(self):
        endpoint = f"/api/seller/shops/{self.shop.pk}/social-links/"
        links = {"instagram": "https://www.instagram.com/shop.name/?igsh=example", "tiktok": "https://www.tiktok.com/@shop.name"}
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(endpoint, {"socialLinks": links}, content_type="application/json").status_code, 404)
        self.client.force_login(self.owner)
        for address in ("http://instagram.com/shop.name", "https://instagram.com.example/shop", "https://evil.example@instagram.com/shop"):
            invalid = self.client.post(endpoint, {"socialLinks": {"instagram": address}}, content_type="application/json")
            self.assertEqual(invalid.status_code, 400)
        saved = self.client.post(endpoint, {"socialLinks": links}, content_type="application/json")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(saved.json()["shop"]["socialLinks"]["instagram"], "https://instagram.com/shop.name")
        self.client.logout()
        page = self.client.get(f"/shops/{self.shop.pk}/")
        self.assertEqual(page.context["page_data"]["shop"]["socialLinks"]["tiktok"], "https://tiktok.com/@shop.name")
