"""Trend charts drawn with Matplotlib and sent to the browser as PNG images."""

from datetime import datetime
from io import BytesIO

from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure

# measure -> (title, unit)
MEASURES = {
    "ph": ("pH", ""),
    "dissolved_oxygen": ("Dissolved oxygen", "mg/L"),
    "temperature": ("Temperature", "°C"),
    "salinity": ("Salinity", "ppt"),
}


# The same colours as static/css/style.css, because an image cannot read them.
THEMES = {
    "dark": {
        "surface": "#111d21", "text": "#eaf2f3", "muted": "#97adb3",
        "grid": "#21343a", "line": "#6ac6ea", "danger": "#ff8a7c",
    },
    "light": {
        "surface": "#ffffff", "text": "#17252e", "muted": "#4a5d69",
        "grid": "#d9e2e8", "line": "#14607f", "danger": "#a32117",
    },
}


def make_chart(measure, rows, low, high, theme="dark"):
    """Draw one measure over time, with its limits as dashed lines.

    rows are readings, oldest first. Returns the PNG image as bytes.
    """
    title, unit = MEASURES[measure]
    colors = THEMES[theme]
    # Figure is used directly (not pyplot), so no window or backend is needed.
    figure = Figure(figsize=(6, 3), dpi=150, facecolor=colors["surface"])
    axes = figure.subplots()
    axes.set_facecolor(colors["surface"])

    if rows:
        times = [datetime.fromisoformat(row["recorded_at"]) for row in rows]
        values = [row[measure] for row in rows]
        axes.plot(times, values, color=colors["line"], linewidth=2, zorder=2)
        for time, value in zip(times, values):
            outside = (low is not None and value < low) or (high is not None and value > high)
            # A diamond as well as another colour, so colour is not the only sign.
            axes.plot(
                time, value, marker="D" if outside else "o", markersize=9, zorder=3,
                color=colors["danger"] if outside else colors["line"],
                markeredgecolor=colors["surface"], markeredgewidth=1.5,
            )
        for limit, word, side in ((low, "min", "top"), (high, "max", "bottom")):
            if limit is None:
                continue
            axes.axhline(limit, color=colors["muted"], linewidth=1.5, linestyle=(0, (4, 3)), zorder=1)
            # Written to the right of the plot, where no point can cover it.
            axes.annotate(
                f"{word} {limit:g}", (1, limit), xycoords=("axes fraction", "data"),
                xytext=(6, 0), textcoords="offset points", va="center",
                fontsize=9, color=colors["text"],
            )
        axes.margins(x=0.06, y=0.15)
        locator = AutoDateLocator(minticks=2, maxticks=6)
        axes.xaxis.set_major_locator(locator)
        axes.xaxis.set_major_formatter(ConciseDateFormatter(locator))
        axes.xaxis.get_offset_text().set_color(colors["muted"])
        axes.grid(axis="y", color=colors["grid"], linewidth=0.8)
    else:
        axes.text(
            0.5, 0.5, "No readings yet", ha="center", va="center",
            color=colors["muted"], transform=axes.transAxes,
        )
        axes.set_xticks([])
        axes.set_yticks([])

    axes.set_axisbelow(True)
    axes.tick_params(colors=colors["muted"], labelsize=9, length=0)
    for side in ("top", "right", "left"):
        axes.spines[side].set_visible(False)
    axes.spines["bottom"].set_color(colors["grid"])
    axes.set_title(
        f"{title} {f'({unit})' if unit else ''}".strip(),
        loc="left", fontsize=11, fontweight="bold", color=colors["text"],
    )
    figure.tight_layout()

    buffer = BytesIO()
    figure.savefig(buffer, format="png", facecolor=colors["surface"])
    return buffer.getvalue()
