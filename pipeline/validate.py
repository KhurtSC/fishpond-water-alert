from datetime import datetime

from pipeline.base import PipelineStage
from pipeline.exceptions import InvalidReadingError

# The one place for the rules of each measure. Change a number here and the
# form (min, max, step and messages), the CSV import, the API, the pipeline and
# the Limits page all follow, for example "max": 350 for salinity.
#
# min / max   - a value outside is a typing or sensor error and is refused.
# step        - the smallest change the form offers (0.01 means two decimals).
# warn_below  - a value under this is allowed but shown as a warning to check.
# warn_above  - the same, for values over this. None means no warning.
#
# These are not the alert limits, which each farm sets on the Limits page.
MEASURE_RULES = {
    "ph": {"min": 0, "max": 14, "step": 0.01, "warn_below": 4, "warn_above": 10},
    "dissolved_oxygen": {"min": 0, "max": 20, "step": 0.1, "warn_below": 2, "warn_above": 15},
    "temperature": {"min": -2, "max": 40, "step": 0.1, "warn_below": None, "warn_above": 35},
    "salinity": {"min": 0, "max": 45, "step": 0.1, "warn_below": None, "warn_above": None},
}

# Values outside these ranges are treated as typing or file errors.
POSSIBLE_RANGES = {field: (rule["min"], rule["max"]) for field, rule in MEASURE_RULES.items()}


def unusual_values(reading):
    """Return (field, "low" or "high", bound) for each allowed but unusual value.

    reading holds numbers, as validate_reading() returns them.
    """
    found = []
    for field, rule in MEASURE_RULES.items():
        value = reading.get(field)
        if value is None:
            continue
        if rule["warn_below"] is not None and value < rule["warn_below"]:
            found.append((field, "low", rule["warn_below"]))
        elif rule["warn_above"] is not None and value > rule["warn_above"]:
            found.append((field, "high", rule["warn_above"]))
    return found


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