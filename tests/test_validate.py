import unittest

from pipeline.exceptions import InvalidReadingError
from pipeline.validate import ValidateStage, validate_reading


class TestValidate(unittest.TestCase):
    def setUp(self):
        self.reading = {
            "pond_id": "1",
            "recorded_at": "2026-12-10 08:00",
            "ph": "7.5",
            "dissolved_oxygen": "6.0",
            "temperature": "29",
            "salinity": "15",
        }

    def test_good_reading(self):
        self.assertEqual(validate_reading(self.reading)["ph"], 7.5)

    def test_impossible_ph(self):
        self.reading["ph"] = "15"
        with self.assertRaises(InvalidReadingError):
            validate_reading(self.reading)

    def test_ph_on_the_boundary(self):
        self.reading["ph"] = "14"
        self.assertEqual(validate_reading(self.reading)["ph"], 14)

    def test_missing_value(self):
        self.reading["salinity"] = ""
        with self.assertRaises(InvalidReadingError):
            validate_reading(self.reading)

    def test_stage_separates_bad_rows(self):
        stage = ValidateStage()
        bad = dict(self.reading, ph="abc")
        self.assertEqual(len(stage.run([self.reading, bad])), 1)
        self.assertEqual(len(stage.rejected), 1)


if __name__ == "__main__":
    unittest.main()