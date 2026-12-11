import unittest

from pipeline.clean import CleanStage


class TestClean(unittest.TestCase):
    def setUp(self):
        self.stage = CleanStage()
        self.reading = {"pond_id": 1, "recorded_at": "06:00"}

    def test_keeps_different_ponds(self):
        other = {"pond_id": 2, "recorded_at": "06:00"}
        self.assertEqual(len(self.stage.run([self.reading, other])), 2)

    def test_removes_duplicate(self):
        self.assertEqual(len(self.stage.run([self.reading, self.reading])), 1)
        _, reason = self.stage.duplicates[0]
        self.assertEqual(reason, "Pond 1 at 06:00 is a duplicate")

    def test_second_run_forgets_old_duplicates(self):
        self.stage.run([self.reading, self.reading])
        self.stage.run([self.reading])
        self.assertEqual(self.stage.duplicates, [])

    def test_empty_list(self):
        self.assertEqual(self.stage.run([]), [])


if __name__ == "__main__":
    unittest.main()
