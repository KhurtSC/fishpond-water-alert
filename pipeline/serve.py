import json
from pathlib import Path

from pipeline.base import PipelineStage


class ServeStage(PipelineStage):
    name = "serve"

    def __init__(self, folder):
        self.folder = Path(folder)

    def run(self, records):
        """Save a summary that the dashboard can show."""
        summary = {
            "readings": len(records),
            "readings_with_alerts": sum(1 for r in records if r["alerts"]),
        }
        path = self.folder / "summary.json"
        path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return records