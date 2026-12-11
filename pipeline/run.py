import json
from datetime import datetime
from pathlib import Path
from time import perf_counter

from pipeline.acquire import AcquireStage
from pipeline.clean import CleanStage
from pipeline.exceptions import CsvFileError
from pipeline.process import ProcessStage
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage


def run_pipeline(source="data/raw", output="data/processed"):
    """Run every stage in order and save a log of the run."""
    validate = ValidateStage()
    stages = [
        AcquireStage(),
        validate,
        CleanStage(),
        ProcessStage(),
        StoreStage(output),
        ServeStage(output),
    ]
    log = {"run_at": datetime.now().isoformat(timespec="seconds"), "stages": []}
    data = source

    for stage in stages:
        records_in = len(data) if isinstance(data, list) else None
        started = perf_counter()
        try:
            data = stage.run(data)
        except (CsvFileError, OSError) as error:
            log["stages"].append(
                {
                    "name": stage.name,
                    "status": "failed",
                    "message": str(error),
                    "seconds": round(perf_counter() - started, 4),
                }
            )
            break
        if records_in is None:
            records_in = len(data)
        log["stages"].append(
            {
                "name": stage.name,
                "status": "ok",
                "records_in": records_in,
                "records_out": len(data),
                "errors": records_in - len(data),
                "seconds": round(perf_counter() - started, 4),
            }
        )

    log["rejected"] = [reason for _, reason in validate.rejected]
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "last_run.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return log


if __name__ == "__main__":
    for result in run_pipeline()["stages"]:
        print(result)