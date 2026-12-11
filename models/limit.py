from models.exceptions import ValidationError
from pipeline.validate import POSSIBLE_RANGES


class Limit:
    """The safe range of one measure. None means no limit on that side."""

    def __init__(self, measure, low, high):
        self._measure = measure
        self._low = self._check_side(low, "min")
        self._high = self._check_side(high, "max")
        if low is None and high is None:
            raise ValidationError("min and max cannot both be empty")
        if low is not None and high is not None and low >= high:
            raise ValidationError("min must be lower than max")

    def _check_side(self, value, side):
        if value is None:
            return None
        # Python counts True and False as numbers, so they are refused here.
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(f"{side} must be a number or null")
        lowest, highest = POSSIBLE_RANGES[self._measure]
        if not lowest <= value <= highest:
            raise ValidationError(f"{side} must be from {lowest} to {highest}")
        return value

    def to_dict(self):
        return {"measure": self._measure, "min": self._low, "max": self._high}
