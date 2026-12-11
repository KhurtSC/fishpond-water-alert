import csv
from pathlib import Path

from pipeline.base import PipelineStage
from pipeline.validate import POSSIBLE_RANGES

COLUMNS = ["pond_id", "recorded_at", *POSSIBLE_RANGES, "alerts"]


class StoreStage(PipelineStage):
    name = "store"

    def __init__(self, folder, save=None):
        self.folder = Path(folder)
        self.save = save  # for example save_readings from db.py
        self.saved = []
        self.skipped = []

    def run(self, records):
        """Save the readings to a CSV file and, if given, the database."""
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / "readings.csv"
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=COLUMNS)
            writer.writeheader()
            for record in records:
                writer.writerow({**record, "alerts": "; ".join(record["alerts"])})
        if self.save:
            result = self.save(records)
            self.saved = result["saved"]
            self.skipped = result["skipped"]
        return records