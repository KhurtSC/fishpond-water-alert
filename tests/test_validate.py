import unittest

from pipeline.exceptions import InvalidReadingError
from pipeline.validate import (
    MEASURE_RULES,
    POSSIBLE_RANGES,
    ValidateStage,
    unusual_values,
    validate_reading,
)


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

    def test_ranges_come_from_the_rules(self):
        for field, rule in MEASURE_RULES.items():
            self.assertEqual(POSSIBLE_RANGES[field], (rule["min"], rule["max"]))

    def test_new_limits(self):
        refused = {"dissolved_oxygen": "20.1", "temperature": "-2.1", "salinity": "45.1"}
        for field, text in refused.items():
            with self.subTest(field=field), self.assertRaises(InvalidReadingError):
                validate_reading(dict(self.reading, **{field: text}))
        self.assertEqual(validate_reading(dict(self.reading, temperature="-2"))["temperature"], -2)

    def test_negative_values_are_refused(self):
        for field, text in {"ph": "-158", "dissolved_oxygen": "-98", "temperature": "-23", "salinity": "-44"}.items():
            with self.subTest(field=field), self.assertRaises(InvalidReadingError):
                validate_reading(dict(self.reading, **{field: text}))

    def test_not_a_number_is_refused(self):
        for text in ("nan", "inf", "-inf"):
            with self.subTest(text=text), self.assertRaises(InvalidReadingError):
                validate_reading(dict(self.reading, ph=text))


class TestUnusualValues(unittest.TestCase):
    def test_normal_values(self):
        normal = {"ph": 7.2, "dissolved_oxygen": 8.5, "temperature": 18, "salinity": 35}
        self.assertEqual(unusual_values(normal), [])

    def test_unusual_values(self):
        reading = {"ph": 3.5, "dissolved_oxygen": 16, "temperature": 36, "salinity": 44}
        self.assertEqual(
            unusual_values(reading),
            [("ph", "low", 4), ("dissolved_oxygen", "high", 15), ("temperature", "high", 35)],
        )

    def test_bounds_are_not_unusual(self):
        reading = {"ph": 4, "dissolved_oxygen": 15, "temperature": 35, "salinity": 0}
        self.assertEqual(unusual_values(reading), [])


if __name__ == "__main__":
    unittest.main()
