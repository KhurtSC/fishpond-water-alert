import json
import time
import unittest
from unittest.mock import patch

import requests

from services import weather

FAKE = {"daily": {"temperature_2m_max": [33.0], "precipitation_sum": [12.5]}}


class TestWeather(unittest.TestCase):
    def setUp(self):
        weather._cache.clear()

    @patch("services.weather.requests.get")
    def test_success(self, fake_get):
        fake_get.return_value.json.return_value = FAKE
        self.assertEqual(weather.get_weather()["rain_mm"], 12.5)

    @patch("services.weather.requests.get")
    def test_timeout(self, fake_get):
        fake_get.side_effect = requests.Timeout
        self.assertFalse(weather.get_weather()["ok"])

    @patch("services.weather.requests.get")
    def test_error_answers(self, fake_get):
        # 429 means too many requests, 500 is an error on their server.
        for status in (429, 500):
            with self.subTest(status=status):
                answer = requests.Response()
                answer.status_code = status
                # Good data, so only the status can cause the refusal.
                answer._content = json.dumps(FAKE).encode()
                fake_get.return_value = answer
                self.assertEqual(weather.get_weather(), weather.UNAVAILABLE)

    @patch("services.weather.requests.get")
    def test_answer_with_missing_data(self, fake_get):
        for answer in (
            {},
            {"daily": None},
            {"daily": {"temperature_2m_max": [33.0]}},
            {"daily": {"temperature_2m_max": [], "precipitation_sum": []}},
            {"daily": {"temperature_2m_max": [None], "precipitation_sum": [None]}},
        ):
            with self.subTest(answer=answer):
                fake_get.return_value.json.return_value = answer
                self.assertEqual(weather.get_weather(), weather.UNAVAILABLE)

    @patch("services.weather.requests.get")
    def test_failure_reason_is_logged(self, fake_get):
        fake_get.side_effect = requests.Timeout("too slow")
        with self.assertLogs("services.weather", level="WARNING") as logs:
            weather.get_weather()
        self.assertIn("too slow", logs.output[0])

    @patch("services.weather.requests.get")
    def test_failure_is_not_kept(self, fake_get):
        fake_get.side_effect = requests.Timeout
        weather.get_weather()
        fake_get.side_effect = None
        fake_get.return_value.json.return_value = FAKE
        self.assertTrue(weather.get_weather()["ok"])

    @patch("services.weather.requests.get")
    def test_old_answer_is_replaced(self, fake_get):
        fake_get.return_value.json.return_value = FAKE
        weather.get_weather()
        later = time.time() + weather.CACHE_SECONDS
        with patch("services.weather.time.time", return_value=later):
            weather.get_weather()
        self.assertEqual(fake_get.call_count, 2)

    @patch("services.weather.requests.get")
    def test_second_call_uses_cache(self, fake_get):
        fake_get.return_value.json.return_value = FAKE
        weather.get_weather()
        weather.get_weather()
        self.assertEqual(fake_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()
