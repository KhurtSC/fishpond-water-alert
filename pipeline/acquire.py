import csv
from pathlib import Path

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


def find_csv_files(folder):
    """Find CSV files in a folder and all its subfolders (recursion)."""
    files = []
    for path in sorted(Path(folder).iterdir()):
        if path.is_dir():
            files.extend(find_csv_files(path))
        elif path.suffix.lower() == ".csv":
            files.append(path)
    return files


class AcquireStage(PipelineStage):
    name = "acquire"

    def run(self, source):
        """Accept form readings (a list), a CSV file or a folder."""
        if isinstance(source, list):
            return source
        if not Path(source).is_dir():
            return read_csv(source)
        rows = []
        for path in find_csv_files(source):
            rows.extend(read_csv(path))
        return rows