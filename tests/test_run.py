import tempfile
import unittest

from pipeline.base import PipelineStage
from pipeline.run import run_pipeline


class TestRun(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_sample_data(self):
        log = run_pipeline("data/raw", self.folder.name)
        self.assertEqual(log["stages"][-1]["records_out"], 22)
        self.assertEqual(
            log["rejected"],
            [
                "Pond 3 at 2026-12-06 06:00: ph must be from 0 to 14",
                "Pond 4 at 2026-12-06 06:00: dissolved_oxygen must be a number",
                "Pond 1 at 2026-12-01 06:00 is a duplicate",
            ],
        )

    def test_parent_stage_cannot_run(self):
        with self.assertRaises(NotImplementedError):
            PipelineStage().run([])

    def test_missing_file(self):
        log = run_pipeline("nothing.csv", self.folder.name)
        self.assertEqual(log["stages"][0]["status"], "failed")

    def test_no_readings(self):
        log = run_pipeline([], self.folder.name)
        self.assertEqual(log["stages"][-1]["records_out"], 0)


if __name__ == "__main__":
    unittest.main()
