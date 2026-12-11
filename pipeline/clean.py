from pipeline.base import PipelineStage, describe_row


class CleanStage(PipelineStage):
    name = "clean"

    def __init__(self):
        self.duplicates = []  # (record, reason), like ValidateStage.rejected

    def run(self, records):
        """Keep only the first reading for each pond and time."""
        self.duplicates = []
        seen = set()
        unique = []
        for record in records:
            key = (record["pond_id"], record["recorded_at"])
            if key in seen:
                reason = f"{describe_row(record)} is a duplicate"
                self.duplicates.append((record, reason))
            else:
                seen.add(key)
                unique.append(record)
        return unique
