from pipeline.base import PipelineStage


class CleanStage(PipelineStage):
    name = "clean"

    def __init__(self):
        self.duplicates = []

    def run(self, records):
        """Keep only the first reading for each pond and time."""
        self.duplicates = []
        seen = set()
        unique = []
        for record in records:
            key = (record["pond_id"], record["recorded_at"])
            if key in seen:
                self.duplicates.append(record)
            else:
                seen.add(key)
                unique.append(record)
        return unique