import csv

from pipeline.base import PipelineStage
from pipeline.exceptions import CsvFileError
from pipeline.validate import POSSIBLE_RANGES

REQUIRED_COLUMNS = {"pond_id", "recorded_at"} | set(POSSIBLE_RANGES)


def read_csv(path):
    """Read a CSV file into a list of dictionaries."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as file:
            reader = csv.DictReader(file)
            headers = [name.strip().lower() for name in reader.fieldnames or []]
            missing = REQUIRED_COLUMNS - set(headers)
            if missing:
                raise CsvFileError(f"Missing columns: {', '.join(sorted(missing))}")
            reader.fieldnames = headers
            rows = []
            for row in reader:
                if not any(row.values()):
                    continue  # skip blank rows
                rows.append(row)
            return rows
    except (OSError, UnicodeDecodeError):
        raise CsvFileError("The file could not be read")


class AcquireStage(PipelineStage):
    name = "acquire"

    def run(self, source):
        """Accept a CSV path, or a list of readings from a form."""
        if isinstance(source, list):
            return source
        return read_csv(source)