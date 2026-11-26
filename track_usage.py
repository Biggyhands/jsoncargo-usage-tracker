import logging
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import dotenv_values

from usage_tracker.files import exclusive_run
from usage_tracker.jsoncargo import fetch_snapshot
from usage_tracker.notifications import notify_if_quota_reached
from usage_tracker.reports import read_history, write_csv, write_workbook

PROJECT_DIR = Path(__file__).resolve().parent
TIME_ZONE = ZoneInfo("America/Bogota")


def run(project_dir):
    csv_path = project_dir / "usage_history.csv"
    workbook = project_dir / "usage_history.xlsx"
    config = dotenv_values(project_dir / ".env", interpolate=False)
    with exclusive_run(project_dir / "usage_history.lock"):
        now = datetime.now(TIME_ZONE)
        snapshots, current_format = read_history(csv_path)
        snapshot = next((item for item in snapshots if item.date == now.date()), None)
        if snapshot is None:
            api_key = (config.get("JSONCARGO_API_KEY") or "").strip()
            snapshot = fetch_snapshot(api_key, now)
            snapshots.append(snapshot)
            write_csv(csv_path, snapshots)
            logging.info(
                "Saved usage for %s. Used %d of %d requests, %d remaining.",
                snapshot.date, snapshot.requests_made, snapshot.requests_total,
                snapshot.requests_available,
            )
        else:
            logging.info("Usage is already recorded for %s.", snapshot.date)
            if not current_format:
                write_csv(csv_path, snapshots)

        workbook_failed = False
        if not workbook.exists() or workbook.stat().st_mtime_ns < csv_path.stat().st_mtime_ns:
            try:
                write_workbook(workbook, snapshots)
            except OSError as error:
                logging.error("Could not update the Excel report (%s).", type(error).__name__)
                workbook_failed = True

        notify_if_quota_reached(snapshot, config, project_dir / "alert_state.json")
        return int(workbook_failed)


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            RotatingFileHandler(
                PROJECT_DIR / "usage_tracker.log",
                maxBytes=200_000,
                backupCount=2,
                encoding="utf-8",
            ),
        ],
    )
    try:
        return run(PROJECT_DIR)
    except RuntimeError as error:
        logging.error("%s", error)
    except (OSError, ValueError) as error:
        logging.error("Could not complete the run (%s).", type(error).__name__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
