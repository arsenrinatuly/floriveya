import io
import json
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from .product_translation import translate_texts


class GeminiTranslationTests(SimpleTestCase):
    @override_settings(GEMINI_API_KEY="example-key")
    @patch("marketplace.product_translation.urlopen")
    def test_adapter_parses_structured_response_and_only_sends_listing(self, urlopen):
        data = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": '{"title":"Ақ қызғалдақ","description":"Сыйлық қорабы"}'},
        ]}}]}
        urlopen.return_value.__enter__.return_value = io.BytesIO(json.dumps(data).encode())
        self.assertEqual(translate_texts("ru", "kk", ["Белые тюльпаны", "Подарочная коробка"]), ("Ақ қызғалдақ", "Сыйлық қорабы"))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("X-goog-api-key"), "example-key")
        self.assertNotIn("example-key", request.full_url)
        body = json.loads(request.data)
        self.assertEqual(json.loads(body["contents"][0]["parts"][0]["text"]), {
            "title": "Белые тюльпаны", "description": "Подарочная коробка",
        })
