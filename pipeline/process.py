from pipeline.base import PipelineStage

# (minimum, maximum); None means there is no limit on that side.
# Starting values for warm-water fish such as tilapia (see README).
DEFAULT_LIMITS = {
    "ph": (6.5, 8.5),
    "dissolved_oxygen": (4.0, None),
    "temperature": (22, 32),
    "salinity": (None, 25),
}


def find_alerts(reading, limits=DEFAULT_LIMITS):
    """Return a message for every value outside its limits."""
    alerts = []
    for field, (low, high) in limits.items():
        value = reading[field]
        label = "pH" if field == "ph" else field.replace("_", " ")
        if low is not None and value < low:
            alerts.append(f"Low {label}: {value} (minimum {low})")
        elif high is not None and value > high:
            alerts.append(f"High {label}: {value} (maximum {high})")
    return alerts


class ProcessStage(PipelineStage):
    name = "process"

    def __init__(self, limits=DEFAULT_LIMITS):
        self.limits = limits

    def run(self, records):
        """Add an alerts list to each reading."""
        return [
            {**record, "alerts": find_alerts(record, self.limits)}
            for record in records
        ]