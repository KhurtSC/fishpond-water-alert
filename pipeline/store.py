import csv
from pathlib import Path

from pipeline.base import PipelineStage
from pipeline.validate import POSSIBLE_RANGES

COLUMNS = ["pond_id", "recorded_at", *POSSIBLE_RANGES, "alerts"]


class StoreStage(PipelineStage):
    name = "store"

    def __init__(self, folder):
        self.folder = Path(folder)

    def run(self, records):
        """Save the processed readings to a CSV file."""
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / "readings.csv"
        with open(path, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=COLUMNS)
            writer.writeheader()
            for record in records:
                writer.writerow({**record, "alerts": "; ".join(record["alerts"])})
        return records