from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import City, Product, Shop


class StorefrontLocaleTests(TestCase):
    def setUp(self):
        self.seller = get_user_model().objects.create_user(username="seller")
        self.city = City.objects.create(name="Астана", name_kk="Астана")
        self.shop = Shop.objects.create(city=self.city, owner=self.seller, name="Белая ветка")
        self.product = Product.objects.create(
            shop=self.shop, category="bouquets", title="Белые цветы",
            description="Букет в бумаге", image="flowers.jpg", price=5000,
        )

    @patch("marketplace.product_translation.translate_texts")
    def test_manual_translation_search_and_original_fallback(self, translate):
        translate.return_value = ["Ақ гүлдер", "Қағаздағы гүлшоқ"]
        self.client.force_login(self.seller)
        url = f"/api/seller/shops/{self.shop.pk}/products/{self.product.pk}/"
        fields = {
            "title": self.product.title, "description": self.product.description,
            "source_language": "ru", "category": "bouquets", "price": self.product.price, "active": "on",
        }
        response = self.client.post(url, {
            **fields, "manual_en": "1", "title_en": "White Flowers", "description_en": "Wrapped bouquet",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["product"]["translations"]["en"]["manual"])
        translate.assert_called_once_with("ru", "kk", [self.product.title, self.product.description])
        matches = self.client.get("/api/catalog/", {"city": self.city.pk, "lang": "en", "q": "wrapped"})
        self.assertEqual(matches.headers["Content-Language"], "en")
        self.assertEqual(matches.json()["products"][0]["title"], "White Flowers")
        self.assertContains(self.client.get(f"/products/{self.product.pk}/"), "White Flowers")

        response = self.client.post(url, {**fields, "title": "Белые тюльпаны"})
        self.assertTrue(response.json()["product"]["translations"]["en"]["stale"])
        matches = self.client.get("/api/catalog/", {"city": self.city.pk, "q": "wrapped"})
        self.assertEqual(matches.json()["products"], [])
        product = self.client.get("/api/catalog/", {"city": self.city.pk}).json()["products"][0]
        self.assertEqual((product["title"], product["contentLanguage"]), ("Белые тюльпаны", "ru"))

    def test_locale_cookie_and_localized_documents(self):
        self.assertContains(self.client.get("/privacy/?lang=kk"), 'lang="kk"')
        terms = self.client.get("/terms/")
        self.assertContains(terms, "Пайдалану шарттары")
        self.assertContains(terms, "Платформа және сатушылар")
        self.assertIn("Cookie", terms.headers["Vary"])
        invalid = self.client.get("/terms/?lang=invalid")
        self.assertEqual(invalid.headers["Content-Language"], "kk")
