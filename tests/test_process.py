import unittest

from pipeline.process import ProcessStage, find_alerts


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