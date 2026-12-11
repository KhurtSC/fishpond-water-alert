import tempfile
import unittest
from pathlib import Path

from pipeline.acquire import AcquireStage, find_csv_files, read_csv
from pipeline.exceptions import CsvFileError


HEADER = "pond_id,recorded_at,ph,dissolved_oxygen,temperature,salinity\n"
ROW = "1,2026-12-10 06:00,7.5,6,29,15\n"


class TestAcquire(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def write(self, name, text):
        """Create a file, with its folder if needed, and return its path."""
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_reads_sample_file(self):
        self.assertEqual(len(read_csv("data/raw/readings.csv")), 25)

    def test_missing_file(self):
        with self.assertRaises(CsvFileError):
            read_csv("data/raw/nothing.csv")

    def test_empty_form_list(self):
        self.assertEqual(AcquireStage().run([]), [])

    def test_missing_column(self):
        path = self.write("bad.csv", "pond_id,ph\n1,7.5\n")
        with self.assertRaises(CsvFileError) as caught:
            read_csv(path)
        self.assertIn("dissolved_oxygen", str(caught.exception))

    def test_file_without_rows(self):
        self.assertEqual(read_csv(self.write("empty.csv", HEADER)), [])

    def test_blank_rows_are_skipped(self):
        path = self.write("blank.csv", HEADER + ",,,,,\n" + ROW)
        self.assertEqual(len(read_csv(path)), 1)

    def test_finds_files_in_subfolders(self):
        self.write("a.csv", HEADER + ROW)
        self.write("north/b.csv", HEADER + ROW)
        self.write("north/old/c.CSV", HEADER + ROW)
        self.write("north/notes.txt", "not a CSV file")
        names = [path.name for path in find_csv_files(self.folder)]
        self.assertEqual(names, ["a.csv", "b.csv", "c.CSV"])
        self.assertEqual(len(AcquireStage().run(self.folder)), 3)

    def test_empty_folder(self):
        self.assertEqual(AcquireStage().run(self.folder), [])


if __name__ == "__main__":
    unittest.main()
