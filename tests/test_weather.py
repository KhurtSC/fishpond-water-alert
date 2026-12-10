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
    def test_second_call_uses_cache(self, fake_get):
        fake_get.return_value.json.return_value = FAKE
        weather.get_weather()
        weather.get_weather()
        self.assertEqual(fake_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()