import tempfile
import unittest

from pipeline.run import run_pipeline


class TestRun(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_sample_data(self):
        log = run_pipeline("data/raw", self.folder.name)
        self.assertEqual(log["stages"][-1]["records_out"], 22)
        self.assertEqual(len(log["rejected"]), 2)

    def test_missing_file(self):
        log = run_pipeline("nothing.csv", self.folder.name)
        self.assertEqual(log["stages"][0]["status"], "failed")

    def test_no_readings(self):
        log = run_pipeline([], self.folder.name)
        self.assertEqual(log["stages"][-1]["records_out"], 0)


if __name__ == "__main__":
    unittest.main()