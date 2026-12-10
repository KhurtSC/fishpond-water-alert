import unittest

from pipeline.acquire import AcquireStage, read_csv
from pipeline.exceptions import CsvFileError


class TestAcquire(unittest.TestCase):
    def test_reads_sample_file(self):
        self.assertEqual(len(read_csv("data/raw/readings.csv")), 25)

    def test_missing_file(self):
        with self.assertRaises(CsvFileError):
            read_csv("data/raw/nothing.csv")

    def test_empty_form_list(self):
        self.assertEqual(AcquireStage().run([]), [])


if __name__ == "__main__":
    unittest.main()