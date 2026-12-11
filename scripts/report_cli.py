"""Print the daily log report in the terminal. Run: python -m scripts.report_cli"""

from db import init_db
from models.exceptions import ValidationError
from reports import get_daily_report, parse_day


def print_report(day, rows):
    """Print one report as simple text lines."""
    print(f"\nDaily report for {day}")
    if not rows:
        print("No readings on this date.")
        return
    alert_count = 0
    for row in rows:
        print(
            f"{row['recorded_at']}  {row['pond']:<10} "
            f"pH {row['ph']}  O2 {row['dissolved_oxygen']}  "
            f"temp {row['temperature']}  salinity {row['salinity']}"
        )
        if row["alerts"]:
            alert_count += 1
            print(f"    ALERT: {row['alerts']}")
    print(f"{len(rows)} reading(s), {alert_count} with alerts.")


def main():
    init_db()
    print("Fish pond daily report. Type q to quit.")
    while True:
        text = input("Date (YYYY-MM-DD, empty for today): ").strip()
        if text.lower() == "q":
            break
        try:
            day = parse_day(text)
        except ValidationError as error:
            print(f"Error: {error}")
            continue  # ask again

        print_report(day, get_daily_report(day))

        again = input("Another report? (y/n): ").strip().lower()
        if again != "y":
            break
    print("Goodbye.")


if __name__ == "__main__":
    main()
