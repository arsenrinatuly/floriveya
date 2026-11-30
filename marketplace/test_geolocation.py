from urllib.parse import quote

from django.test import TestCase, override_settings

from .models import City


@override_settings(GEOLOCATION_FROM_VERCEL=True)
class CityDetectionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.almaty = City.objects.create(name="Алматы", name_kk="Алматы")
        cls.astana = City.objects.create(name="Астана", name_kk="Астана")
        cls.oskemen = City.objects.create(name="Усть-Каменогорск", name_kk="Өскемен")

    def detect(self, name, country="KZ"):
        return self.client.get("/api/bootstrap/", headers={
            "X-Vercel-IP-City": name, "X-Vercel-IP-Country": country,
        })

    def test_known_names_are_matched_in_each_locale(self):
        for value, pk in (("Almaty", self.almaty.pk), ("Nur-Sultan", self.astana.pk), (quote("Өскемен"), self.oskemen.pk)):
            with self.subTest(value=value):
                response = self.detect(value)
                self.assertEqual(response.json()["detectedCity"], pk)
                self.assertIn("no-store", response.headers["Cache-Control"])

    def test_unknown_or_outside_kazakhstan_requires_manual_selection(self):
        self.assertIsNone(self.detect("Unknown").json()["detectedCity"])
        self.assertIsNone(self.detect("Almaty", country="US").json()["detectedCity"])
        self.assertIsNone(self.client.get("/api/bootstrap/").json()["detectedCity"])

    @override_settings(GEOLOCATION_FROM_VERCEL=False)
    def test_off_host_geolocation_headers_are_ignored(self):
        self.assertIsNone(self.detect("Almaty").json()["detectedCity"])
