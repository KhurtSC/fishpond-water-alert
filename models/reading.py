from models.exceptions import ValidationError
from pipeline.exceptions import InvalidReadingError
from pipeline.process import find_alerts
from pipeline.validate import validate_reading


class Reading:
    """One water reading, checked with the same rules as the pipeline."""

    def __init__(self, values, reading_id=None):
        self._id = reading_id
        try:
            self._values = validate_reading(values)
        except InvalidReadingError as error:
            # Converted, so the API only has to know our own errors.
            raise ValidationError(str(error)) from error

    @property
    def pond_id(self):
        return self._values["pond_id"]

    def to_record(self, limits):
        """Return the reading with its alerts, ready for save_readings()."""
        return {**self._values, "alerts": find_alerts(self._values, limits)}

    def to_dict(self):
        recorded_at = self._values["recorded_at"].isoformat(
            sep=" ", timespec="seconds"
        )
        return {"id": self._id, **self._values, "recorded_at": recorded_at}
