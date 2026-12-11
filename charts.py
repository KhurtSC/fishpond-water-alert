"""Trend charts drawn with Matplotlib and sent to the browser as PNG images."""

from datetime import datetime
from io import BytesIO

from matplotlib.figure import Figure

# measure -> (title, unit)
MEASURES = {
    "ph": ("pH", ""),
    "dissolved_oxygen": ("Dissolved oxygen", "mg/L"),
    "temperature": ("Temperature", "°C"),
    "salinity": ("Salinity", "ppt"),
}


def make_chart(measure, rows, low, high):
    """Draw one measure over time, with its limits as dashed lines.

    rows are readings, oldest first. Returns the PNG image as bytes.
    """
    title, unit = MEASURES[measure]
    # Figure is used directly (not pyplot), so no window or backend is needed.
    figure = Figure(figsize=(6, 3), dpi=100)
    axes = figure.subplots()

    if rows:
        times = [datetime.fromisoformat(row["recorded_at"]) for row in rows]
        values = [row[measure] for row in rows]
        axes.plot(times, values, marker="o", color="#1d6fa5")
        if low is not None:
            axes.axhline(low, color="#c0392b", linestyle="--", label=f"minimum {low}")
        if high is not None:
            axes.axhline(high, color="#c0392b", linestyle="--", label=f"maximum {high}")
        if low is not None or high is not None:
            axes.legend(loc="best", fontsize=8)
        figure.autofmt_xdate()
    else:
        axes.text(0.5, 0.5, "No readings yet", ha="center", va="center")
        axes.set_xticks([])
        axes.set_yticks([])

    axes.set_title(f"{title} {f'({unit})' if unit else ''}".strip())
    axes.grid(alpha=0.3)
    figure.tight_layout()

    buffer = BytesIO()
    figure.savefig(buffer, format="png")
    return buffer.getvalue()
