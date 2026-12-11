import unittest

from pipeline.exceptions import InvalidReadingError
from pipeline.validate import POSSIBLE_RANGES, ValidateStage, validate_reading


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

    def test_outside_every_range(self):
        for field, (low, high) in POSSIBLE_RANGES.items():
            for value in (low - 0.1, high + 0.1):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(InvalidReadingError):
                        validate_reading({**self.reading, field: value})

    def test_edge_of_every_range(self):
        for field, edges in POSSIBLE_RANGES.items():
            for value in edges:
                with self.subTest(field=field, value=value):
                    checked = validate_reading({**self.reading, field: value})
                    self.assertEqual(checked[field], value)

    def test_wrong_date(self):
        for date in ("yesterday", "2026-13-01 08:00", "2026-02-30 08:00"):
            with self.subTest(date=date), self.assertRaises(InvalidReadingError):
                validate_reading({**self.reading, "recorded_at": date})

    def test_pond_number(self):
        for pond_id in ("0", "-1", "1.5", "abc"):
            with self.subTest(pond_id=pond_id), self.assertRaises(InvalidReadingError):
                validate_reading({**self.reading, "pond_id": pond_id})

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
