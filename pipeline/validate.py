from datetime import datetime

from pipeline.base import PipelineStage
from pipeline.exceptions import InvalidReadingError

# Values outside these ranges are treated as typing or file errors.
# These are not the alert limits.
POSSIBLE_RANGES = {
    "ph": (0, 14),
    "dissolved_oxygen": (0, 30),
    "temperature": (0, 50),
    "salinity": (0, 60),
}


def get_text(reading, field):
    value = reading.get(field)
    if value is None or str(value).strip() == "":
        raise InvalidReadingError(f"{field} is missing")
    return str(value).strip()


def validate_reading(reading):
    """Return a copy of the reading with correct data types."""
    try:
        pond_id = int(get_text(reading, "pond_id"))
        recorded_at = datetime.fromisoformat(get_text(reading, "recorded_at"))
    except ValueError:
        raise InvalidReadingError("pond_id or recorded_at has a wrong format")

    if pond_id <= 0:
        raise InvalidReadingError("pond_id must be positive")

    result = {"pond_id": pond_id, "recorded_at": recorded_at}

    for field, (low, high) in POSSIBLE_RANGES.items():
        text = get_text(reading, field)
        try:
            number = float(text)
        except ValueError:
            raise InvalidReadingError(f"{field} must be a number")
        if not low <= number <= high:
            raise InvalidReadingError(f"{field} must be from {low} to {high}")
        result[field] = number

    return result


class ValidateStage(PipelineStage):
    name = "validate"

    def __init__(self):
        self.rejected = []

    def run(self, records):
        self.rejected = []
        valid = []
        for record in records:
            try:
                checked = validate_reading(record)
            except InvalidReadingError as error:
                self.rejected.append((record, str(error)))
            else:
                valid.append(checked)
        return valid