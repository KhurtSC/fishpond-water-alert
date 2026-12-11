import json
import sqlite3
from datetime import datetime
from pathlib import Path
from time import perf_counter

from pipeline.acquire import AcquireStage
from pipeline.base import describe_row
from pipeline.clean import CleanStage
from pipeline.exceptions import CsvFileError
from pipeline.process import DEFAULT_LIMITS, ProcessStage
from pipeline.serve import ServeStage
from pipeline.store import StoreStage
from pipeline.validate import ValidateStage


def run_pipeline(
    source="data/raw", output="data/processed", limits=DEFAULT_LIMITS, save=None
):
    """Run every stage in order and save a log of the run."""
    validate = ValidateStage()
    clean = CleanStage()
    store = StoreStage(output, save)
    stages = [
        AcquireStage(),
        validate,
        clean,
        ProcessStage(limits),
        store,
        ServeStage(output),
    ]
    log = {"run_at": datetime.now().isoformat(timespec="seconds"), "stages": []}
    data = source

    for stage in stages:
        records_in = len(data) if isinstance(data, list) else None
        started = perf_counter()
        try:
            data = stage.run(data)
        except (CsvFileError, OSError, sqlite3.Error) as error:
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

    # A reason for every row that was left out.
    log["rejected"] = [
        f"{describe_row(record)}: {reason}" for record, reason in validate.rejected
    ]
    log["rejected"] += [reason for _, reason in clean.duplicates]
    # Readings that are already saved are skipped quietly on a second run.
    log["rejected"] += [
        reason for _, reason in store.skipped if "does not exist" in reason
    ]
    folder = Path(output)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "last_run.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    return log


def main(output="data/processed"):
    """Run the pipeline from the terminal and save the log in the database."""
    # Imported here so that tests of the pipeline never touch the real database.
    from db import get_limits, init_db, save_pipeline_run, save_readings

    init_db()
    log = run_pipeline(output=output, limits=get_limits(), save=save_readings)
    save_pipeline_run(log)
    for result in log["stages"]:
        print(result)
    for reason in log["rejected"]:
        print("Left out:", reason)


if __name__ == "__main__":
    main()
