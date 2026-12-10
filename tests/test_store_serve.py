import json
import tempfile
import unittest
from pathlib import Path

from pipeline.serve import ServeStage
from pipeline.store import StoreStage


class TestStoreAndServe(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.record = {
            "pond_id": 1,
            "recorded_at": "2026-12-10 06:00",
            "ph": 7.5,
            "dissolved_oxygen": 2.0,
            "temperature": 29,
            "salinity": 15,
            "alerts": ["Low dissolved oxygen"],
        }

    def read(self, name):
        return (self.folder / name).read_text(encoding="utf-8")

    def test_store_saves_reading(self):
        StoreStage(self.folder).run([self.record])
        self.assertIn("Low dissolved oxygen", self.read("readings.csv"))

    def test_store_rejects_unprocessed_reading(self):
        del self.record["alerts"]
        with self.assertRaises(KeyError):
            StoreStage(self.folder).run([self.record])

    def test_store_no_readings(self):
        StoreStage(self.folder).run([])
        self.assertEqual(len(self.read("readings.csv").splitlines()), 1)

    def test_serve_counts_alerts(self):
        ServeStage(self.folder).run([self.record])
        summary = json.loads(self.read("summary.json"))
        self.assertEqual(summary["readings_with_alerts"], 1)

    def test_serve_missing_folder(self):
        with self.assertRaises(OSError):
            ServeStage(self.folder / "nothing").run([])

    def test_serve_no_readings(self):
        ServeStage(self.folder).run([])
        self.assertEqual(json.loads(self.read("summary.json"))["readings"], 0)


if __name__ == "__main__":
    unittest.main()