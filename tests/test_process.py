import unittest

from pipeline.process import DEFAULT_LIMITS, ProcessStage, find_alerts


class TestProcess(unittest.TestCase):
    def setUp(self):
        self.reading = {
            "ph": 7.5,
            "dissolved_oxygen": 6.0,
            "temperature": 29,
            "salinity": 15,
        }

    def test_normal_reading(self):
        self.assertEqual(find_alerts(self.reading), [])

    def test_low_oxygen(self):
        self.reading["dissolved_oxygen"] = 2.0
        self.assertEqual(len(find_alerts(self.reading)), 1)

    def test_value_on_the_limit(self):
        self.reading["dissolved_oxygen"] = 4.0
        self.assertEqual(find_alerts(self.reading), [])

    def test_every_limit_is_still_normal(self):
        for field, (low, high) in DEFAULT_LIMITS.items():
            for limit in (low, high):
                if limit is None:
                    continue  # there is no limit on this side
                with self.subTest(field=field, limit=limit):
                    self.assertEqual(find_alerts({**self.reading, field: limit}), [])

    def test_just_outside_each_limit(self):
        for field, value, start in (
            ("ph", 6.4, "Low pH"),
            ("ph", 8.6, "High pH"),
            ("dissolved_oxygen", 3.9, "Low dissolved oxygen"),
            ("temperature", 21.9, "Low temperature"),
            ("temperature", 32.1, "High temperature"),
            ("salinity", 25.1, "High salinity"),
        ):
            with self.subTest(field=field, value=value):
                alerts = find_alerts({**self.reading, field: value})
                self.assertEqual(len(alerts), 1)
                self.assertTrue(alerts[0].startswith(start))

    def test_high_ph(self):
        self.reading["ph"] = 9.4
        result = ProcessStage().run([self.reading])
        self.assertIn("High pH", result[0]["alerts"][0])

    def test_missing_value(self):
        del self.reading["ph"]
        with self.assertRaises(KeyError):
            find_alerts(self.reading)


if __name__ == "__main__":
    unittest.main()
