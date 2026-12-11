def describe_row(record):
    """Name a row for the run log, for example "Pond 1 at 2026-12-01 06:00"."""
    pond = record.get("pond_id") or "?"
    time = str(record.get("recorded_at") or "?")[:16]  # without the seconds
    return f"Pond {pond} at {time}"


class PipelineStage:
    """Parent class of every pipeline stage."""

    name = "stage"

    def run(self, records):
        raise NotImplementedError("Each stage must define run()")
