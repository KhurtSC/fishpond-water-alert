"""How values and alerts are written on the pages.

Nothing here changes what is stored. Alerts are saved as one line of text, so
parse_alert() takes that line apart again to draw its icon, colour and bar.
"""

import re
from datetime import datetime

# measure -> (name, short name, unit, decimals)
MEASURE_INFO = {
    "ph": ("pH", "pH", "", 2),
    "dissolved_oxygen": ("Dissolved oxygen", "Oxygen", "mg/L", 1),
    "temperature": ("Temperature", "Temp", "°C", 1),
    "salinity": ("Salinity", "Salinity", "ppt", 1),
}

# Fish can die within hours without oxygen, so these alerts come first, in red.
CRITICAL_MEASURES = {"dissolved_oxygen"}

# The text written by find_alerts() in pipeline/process.py.
ALERT_PATTERN = re.compile(
    r"(?P<side>Low|High) (?P<label>.+): (?P<value>-?[\d.]+)"
    r" \((?P<word>minimum|maximum) (?P<limit>-?[\d.]+)\)"
)


def fix_ph(text):
    """Write pH correctly, also in alerts that were saved as "Low ph"."""
    return re.sub(r"\bph\b", "pH", str(text), flags=re.IGNORECASE)


def format_value(value, measure):
    """Two decimals for pH and one for the rest, so columns line up."""
    return f"{value:.{MEASURE_INFO[measure][3]}f}"


def format_time(text):
    """"2026-12-10 08:00:00" -> "2026-12-10 08:00"."""
    return str(text).replace("T", " ")[:16]


def time_ago(text, now=None):
    """Say roughly how long ago a saved time was."""
    seconds = ((now or datetime.now()) - datetime.fromisoformat(text)).total_seconds()
    if seconds < 0:
        return "in the future"
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute")):
        count = int(seconds // size)
        if count:
            return f"{count} {name}{'s' if count > 1 else ''} ago"
    return "just now"


def parse_alert(message):
    """Split an alert message into the parts the pages show.

    A message in another format still works: it is shown as plain text.
    """
    alert = {"text": fix_ph(message), "measure": None, "critical": False}
    match = ALERT_PATTERN.fullmatch(message)
    if match is None:
        return alert
    measure = match["label"].lower().replace(" ", "_")
    if measure not in MEASURE_INFO:
        return alert

    value, limit = float(match["value"]), float(match["limit"])
    # The bar starts at 0 and leaves some room after the larger number.
    # A value below 0 (a temperature) is drawn at the start of the bar.
    end = max(value, limit, 0) * 1.25 or 1
    return {
        **alert,
        "measure": measure,
        "critical": measure in CRITICAL_MEASURES,
        "title": fix_ph(f"{match['side']} {match['label']}"),
        "value": format_value(value, measure),
        "limit": f"{match['word'][:3]} {format_value(limit, measure)}",
        "unit": MEASURE_INFO[measure][2],
        "short": MEASURE_INFO[measure][1],
        "value_percent": max(round(value / end * 100, 1), 0),
        "limit_percent": max(round(limit / end * 100, 1), 0),
    }


def alerts_by_measure(messages):
    """Return {measure: alert}, to find the alert that belongs to one cell."""
    alerts = [parse_alert(message) for message in messages]
    return {alert["measure"]: alert for alert in alerts if alert["measure"]}


def initials(name):
    """"Ana Ramos" -> "AR", for the circle beside the user's name."""
    words = name.split()
    return (words[0][0] + (words[-1][0] if len(words) > 1 else "")).upper()


def register_filters(app):
    """Make the functions above available in the templates."""
    app.jinja_env.filters.update(
        fix_ph=fix_ph, number=format_value, short_time=format_time, ago=time_ago,
        initials=initials,
    )
    app.jinja_env.globals["MEASURE_INFO"] = MEASURE_INFO
