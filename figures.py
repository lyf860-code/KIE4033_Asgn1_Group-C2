"""Vector figures for the KIE4033 survey report."""

from pathlib import Path

import numpy as np
from reportlab.graphics import renderPDF, renderSVG
from reportlab.graphics.shapes import Circle, Drawing, Group, Line, Rect, String
from reportlab.lib.colors import Color, HexColor

INK = HexColor("#000000")
MUTED = HexColor("#000000")
GRID = HexColor("#DCE5E8")
TEAL = HexColor("#12696D")
BLUE = HexColor("#2E5F8E")
OCHRE = HexColor("#846124")
PALE_TEAL = HexColor("#DCEFED")
WIDTH = 486


def label(drawing, x, y, text, *, size=9, align="start", color=INK, bold=False):
    drawing.add(String(x, y, text, textAnchor=align, fontSize=size, fillColor=color,
                       fontName="Times-Bold" if bold else "Times-Roman"))


def line(drawing, x1, y1, x2, y2, *, color=GRID, width=0.65):
    drawing.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=width))


def box(drawing, x, y, width, height, *, fill, border=None):
    drawing.add(Rect(x, y, width, height, fillColor=fill, strokeColor=border,
                     strokeWidth=0.9))


def vertical_label(drawing, x, y, text):
    rotated = Group()
    label(rotated, 0, 0, text, align="middle")
    rotated.translate(x, y)
    rotated.rotate(90)
    drawing.add(rotated)


def plot_axes(drawing, left, bottom, width, height, *,
              x_range, y_range, x_ticks, y_ticks, grid_x=False):
    """Draw a numeric axis and return its coordinate transforms."""
    x_min, x_max = x_range
    y_min, y_max = y_range

    def x(value):
        return left + width * (value - x_min) / (x_max - x_min)

    def y(value):
        return bottom + height * (value - y_min) / (y_max - y_min)

    for value in y_ticks:
        line(drawing, left, y(value), left + width, y(value))
        label(drawing, left - 7, y(value) - 3, f"{value:g}", align="end", color=MUTED)
    for value in x_ticks:
        if grid_x:
            line(drawing, x(value), bottom, x(value), bottom + height)
        line(drawing, x(value), bottom - 4, x(value), bottom, color=MUTED)
        label(drawing, x(value), bottom - 16, f"{value:g}", align="middle", color=MUTED)

    line(drawing, left, bottom, left + width, bottom, color=MUTED, width=0.8)
    line(drawing, left, bottom, left, bottom + height, color=MUTED, width=0.8)
    return x, y


def histogram(drawing, values, edges, *, x0, bottom, width, height,
              x_ticks, step, color, title, units):
    counts, edges = np.histogram(values, bins=edges)
    y_max = int(np.ceil(counts.max() / step) * step)
    x, y = plot_axes(
        drawing, x0, bottom, width, height,
        x_range=(edges[0], edges[-1]), y_range=(0, y_max), x_ticks=x_ticks,
        y_ticks=range(0, y_max + 1, step),
    )
    for low, high, count in zip(edges[:-1], edges[1:], counts):
        box(drawing, x(low) + 0.55, bottom, x(high) - x(low) - 1.1,
            y(count) - bottom, fill=color)
    label(drawing, x0, bottom + height + 15, title, size=10.6, bold=True)
    label(drawing, x0 + width / 2, bottom - 30, units, align="middle")


def distributions(data):
    drawing = Drawing(WIDTH, 222)
    vertical_label(drawing, 10, 116, "Number of students")
    histogram(drawing, data["study_hours"].dropna(), np.arange(-0.5, 14.5, 1),
              x0=43, bottom=44, width=122, height=138, x_ticks=(0, 4, 8, 12),
              step=100, color=TEAL, title="Daily study time", units="Hours per day")
    histogram(drawing, data["attendance_pct"].dropna(), np.linspace(0, 100, 21),
              x0=201, bottom=44, width=117, height=138, x_ticks=(0, 25, 50, 75, 100),
              step=200, color=BLUE, title="Class attendance", units="Percent")
    histogram(drawing, data["cgpa"].dropna(), np.linspace(0, 4, 17),
              x0=355, bottom=44, width=118, height=138, x_ticks=(0, 1, 2, 3, 4),
              step=100, color=OCHRE, title="Current CGPA", units="CGPA points")
    return drawing


def study_time(data, results):
    drawing = Drawing(WIDTH, 303)
    left, bottom, width, height = 55, 60, 415, 220
    x, y = plot_axes(drawing, left, bottom, width, height,
                     x_range=(0.4, 3.6), y_range=(0, 4.05),
                     x_ticks=(), y_ticks=(0, 1, 2, 3, 4))
    vertical_label(drawing, 16, bottom + height / 2, "Current CGPA")
    rng = np.random.default_rng(results["random_seed"])
    point_color = Color(0.12, 0.35, 0.39, alpha=0.17)

    for position, group in enumerate(results["study_groups"], start=1):
        values = data.loc[data["study_group"].eq(group["group"]), "cgpa"].dropna()
        offsets = rng.uniform(-0.18, 0.18, size=len(values))
        for offset, score in zip(offsets, values):
            drawing.add(Circle(x(position + offset), y(score), 1.7,
                               fillColor=point_color, strokeColor=None))

        q1, q3 = group["q1"], group["q3"]
        iqr = q3 - q1
        within = values[values.between(q1 - 1.5 * iqr, q3 + 1.5 * iqr)]
        center = x(position)
        line(drawing, center, y(within.min()), center, y(within.max()), color=INK, width=1)
        for end in (within.min(), within.max()):
            line(drawing, center - 8, y(end), center + 8, y(end), color=INK, width=1)
        box(drawing, center - 15, y(q1), 30, y(q3) - y(q1), fill=PALE_TEAL, border=TEAL)
        line(drawing, center - 15, y(group["median"]), center + 15, y(group["median"]),
             color=INK, width=1.6)
        printable_group = group["group"].replace("–", "-")
        label(drawing, center, bottom - 17, printable_group, align="middle", bold=True)
        label(drawing, center, bottom - 31, f"n = {group['n']}", align="middle", color=MUTED)

    label(drawing, left + width / 2, 10, "Daily study time", align="middle")
    return drawing


def attendance(data):
    drawing = Drawing(WIDTH, 292)
    left, bottom, width, height = 55, 50, 415, 218
    x, y = plot_axes(
        drawing, left, bottom, width, height,
        x_range=(-1, 101), y_range=(0, 4.05), x_ticks=(0, 20, 40, 60, 80, 100),
        y_ticks=(0, 1, 2, 3, 4), grid_x=True,
    )
    vertical_label(drawing, 16, bottom + height / 2, "Current CGPA")

    # Keep the measured positions exact and size markers by coordinate frequency.
    counts = data.groupby(["attendance_pct", "cgpa"]).size()
    points = Color(0.10, 0.37, 0.46, alpha=0.53)
    for (percent, grade), count in counts.items():
        radius = 1.45 * np.sqrt(count)
        drawing.add(Circle(x(percent), y(grade), radius, fillColor=points, strokeColor=None))

    label(drawing, left + width / 2, 16, "Average class attendance (%)", align="middle")
    return drawing


def write_figures(data, results, output: Path):
    output.mkdir(parents=True, exist_ok=True)
    figures = {
        "figure_1_distributions": distributions(data),
        "figure_2_study_time": study_time(data, results),
        "figure_3_attendance": attendance(data),
    }
    for name, drawing in figures.items():
        renderPDF.drawToFile(drawing, str(output / f"{name}.pdf"))
        renderSVG.drawToFile(drawing, str(output / f"{name}.svg"))
