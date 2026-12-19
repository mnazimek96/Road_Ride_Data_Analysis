#!/usr/bin/env python3
"""Build a self-contained HTML dashboard from a ride CSV."""

from __future__ import annotations

import argparse
import csv
import html
import math
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean
from typing import Sequence

base_dir = Path(__file__).resolve().parent

REQUIRED_COLUMNS = {
    "timestamp",
    "lat",
    "lon",
    "altitude_m",
    "distance_m",
    "speed_ms",
    "heart_rate_bpm",
    "cadence_rpm",
    "power_w",
}
POWER_BANDS = (
    ("0 W", lambda value: value == 0),
    ("1-99 W", lambda value: 0 < value < 100),
    ("100-149 W", lambda value: 100 <= value < 150),
    ("150-199 W", lambda value: 150 <= value < 200),
    ("200-249 W", lambda value: 200 <= value < 250),
    ("250-299 W", lambda value: 250 <= value < 300),
    ("300+ W", lambda value: value >= 300),
)


@dataclass(frozen=True)
class RideSample:
    timestamp: datetime
    latitude: float
    longitude: float
    altitude_m: float
    distance_m: float
    speed_ms: float
    heart_rate_bpm: float
    cadence_rpm: float
    power_w: float


def load_samples(csv_path: Path) -> list[RideSample]:
    with csv_path.open("r", newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        columns = set(reader.fieldnames or [])
        missing_columns = REQUIRED_COLUMNS - columns
        if missing_columns:
            missing = ", ".join(sorted(missing_columns))
            raise ValueError(f"CSV is missing required columns: {missing}")

        samples: list[RideSample] = []
        numeric_columns = {
            "lat": "latitude",
            "lon": "longitude",
            "altitude_m": "altitude_m",
            "distance_m": "distance_m",
            "speed_ms": "speed_ms",
            "heart_rate_bpm": "heart_rate_bpm",
            "cadence_rpm": "cadence_rpm",
            "power_w": "power_w",
        }

        for line_number, row in enumerate(reader, start=2):
            try:
                timestamp_text = row["timestamp"].strip()
                if timestamp_text.endswith("Z"):
                    timestamp_text = timestamp_text[:-1] + "+00:00"
                timestamp = datetime.fromisoformat(timestamp_text)
                values = {
                    name: float(row[column])
                    for column, name in numeric_columns.items()
                }
                if not all(math.isfinite(value) for value in values.values()):
                    raise ValueError("numeric values must be finite")
                samples.append(RideSample(timestamp=timestamp, **values))
            except (TypeError, ValueError, KeyError) as error:
                raise ValueError(
                    f"Invalid data on CSV line {line_number}: {error}"
                ) from error

    if not samples:
        raise ValueError(f"No ride samples found in {csv_path}")

    return sorted(samples, key=lambda sample: sample.timestamp)


def format_duration(seconds: float) -> str:
    total_seconds = max(0, int(seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds_part = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}"


def downsample(points: Sequence[tuple[float, float]], limit: int = 900) -> list[tuple[float, float]]:
    if len(points) <= limit:
        return list(points)
    stride = math.ceil((len(points) - 1) / (limit - 1))
    sampled = list(points[::stride])
    if sampled[-1] != points[-1]:
        sampled.append(points[-1])
    return sampled


def line_chart(
    title: str,
    points: Sequence[tuple[float, float]],
    x_label: str,
    y_label: str,
    color: str,
) -> str:
    width, height = 900, 300
    left, right, top, bottom = 68, 20, 24, 54
    plot_width = width - left - right
    plot_height = height - top - bottom
    safe_title = html.escape(title)

    if not points:
        return (
            f'<svg viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="{safe_title}"><text x="{width / 2}" y="{height / 2}" '
            'text-anchor="middle" fill="#9aa9bd">No samples available</text></svg>'
        )

    sampled = downsample(points)
    x_values = [point[0] for point in sampled]
    y_values = [point[1] for point in sampled]
    x_min, x_max = min(x_values), max(x_values)
    y_min, y_max = min(y_values), max(y_values)
    if x_min == x_max:
        x_min -= 0.5
        x_max += 0.5
    if y_min >= 0:
        y_min = 0
        y_max = y_max * 1.08 if y_max else 1
    elif y_min == y_max:
        padding = max(abs(y_min) * 0.08, 1)
        y_min -= padding
        y_max += padding
    else:
        padding = (y_max - y_min) * 0.08
        y_min -= padding
        y_max += padding

    def chart_x(value: float) -> float:
        return left + (value - x_min) / (x_max - x_min) * plot_width

    def chart_y(value: float) -> float:
        return top + (y_max - value) / (y_max - y_min) * plot_height

    path = " ".join(
        f"{chart_x(x_value):.1f},{chart_y(y_value):.1f}"
        for x_value, y_value in sampled
    )
    markup = [
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{safe_title}">',
        f'<text class="svg-title" x="{left}" y="15">{safe_title}</text>',
    ]

    for tick in range(5):
        fraction = tick / 4
        y = top + fraction * plot_height
        label = y_max - fraction * (y_max - y_min)
        markup.append(
            f'<line class="grid" x1="{left}" y1="{y:.1f}" '
            f'x2="{width - right}" y2="{y:.1f}"/>'
        )
        markup.append(
            f'<text class="axis-tick" x="{left - 10}" y="{y + 4:.1f}" '
            f'text-anchor="end">{label:.0f}</text>'
        )

    for tick in range(5):
        fraction = tick / 4
        x = left + fraction * plot_width
        label = x_min + fraction * (x_max - x_min)
        markup.append(
            f'<text class="axis-tick" x="{x:.1f}" y="{height - bottom + 20}" '
            f'text-anchor="middle">{label:.1f}</text>'
        )

    markup.extend(
        [
            f'<polyline points="{path}" fill="none" stroke="{color}" '
            'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>',
            f'<text class="axis-label" x="{left + plot_width / 2}" '
            f'y="{height - 8}" text-anchor="middle">{html.escape(x_label)}</text>',
            f'<text class="axis-label" transform="translate(16 '
            f'{top + plot_height / 2}) rotate(-90)" text-anchor="middle">'
            f'{html.escape(y_label)}</text>',
            "</svg>",
        ]
    )
    return "".join(markup)


def bar_chart(title: str, categories: Sequence[str], values: Sequence[float]) -> str:
    width, height = 900, 300
    left, right, top, bottom = 56, 20, 28, 62
    plot_width = width - left - right
    plot_height = height - top - bottom
    maximum = max(values, default=0)
    maximum = maximum or 1
    gap = 12
    bar_width = max(4, (plot_width - gap * (len(values) - 1)) / max(len(values), 1))
    markup = [
        f'<svg viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{html.escape(title)}">',
        f'<text class="svg-title" x="{left}" y="16">{html.escape(title)}</text>',
        f'<line class="grid" x1="{left}" y1="{top + plot_height}" '
        f'x2="{width - right}" y2="{top + plot_height}"/>',
    ]

    for index, (category, value) in enumerate(zip(categories, values)):
        x = left + index * (bar_width + gap)
        bar_height = value / maximum * plot_height
        y = top + plot_height - bar_height
        markup.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" '
            f'height="{bar_height:.1f}" rx="5" class="bar"/>'
        )
        markup.append(
            f'<text class="bar-value" x="{x + bar_width / 2:.1f}" y="{y - 7:.1f}" '
            f'text-anchor="middle">{format_duration(value)}</text>'
        )
        markup.append(
            f'<text class="axis-tick" x="{x + bar_width / 2:.1f}" '
            f'y="{height - bottom + 22}" text-anchor="middle">'
            f'{html.escape(category)}</text>'
        )

    markup.append(
        f'<text class="axis-label" x="{left + plot_width / 2}" '
        f'y="{height - 8}" text-anchor="middle">Time in band (hh:mm:ss)</text>'
    )
    markup.append("</svg>")
    return "".join(markup)


def route_chart(samples: Sequence[RideSample]) -> str:
    width, height = 900, 360
    padding = 36
    latitude_scale = math.cos(math.radians(mean(sample.latitude for sample in samples)))
    coordinates = [
        (sample.longitude * latitude_scale, sample.latitude) for sample in samples
    ]
    x_values = [point[0] for point in coordinates]
    y_values = [point[1] for point in coordinates]
    x_range = max(x_values) - min(x_values)
    y_range = max(y_values) - min(y_values)
    x_range = x_range or 1
    y_range = y_range or 1
    scale = min(
        (width - 2 * padding) / x_range,
        (height - 2 * padding) / y_range,
    )
    drawn_width = x_range * scale
    drawn_height = y_range * scale
    offset_x = (width - drawn_width) / 2
    offset_y = (height - drawn_height) / 2
    points = [
        (
            offset_x + (longitude - min(x_values)) * scale,
            height - offset_y - (latitude - min(y_values)) * scale,
        )
        for longitude, latitude in downsample(coordinates)
    ]
    route_path = " ".join(f"{x:.1f},{y:.1f}" for x, y in points)
    start_x, start_y = points[0]
    end_x, end_y = points[-1]

    return (
        f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="GPS route">'
        '<defs><linearGradient id="route-gradient" x1="0" x2="1" y1="0" y2="1">'
        '<stop offset="0%" stop-color="#55e6c1"/><stop offset="100%" '
        'stop-color="#7c8cff"/></linearGradient></defs>'
        f'<polyline points="{route_path}" fill="none" stroke="url(#route-gradient)" '
        'stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<circle cx="{start_x:.1f}" cy="{start_y:.1f}" r="6" fill="#55e6c1"/>'
        f'<circle cx="{end_x:.1f}" cy="{end_y:.1f}" r="6" fill="#ff7285"/>'
        '<text class="route-label" x="16" y="24">START</text>'
        '<text class="route-label" x="70" y="24">FINISH</text>'
        "</svg>"
    )


def analyze(samples: Sequence[RideSample], moving_speed_threshold_ms: float) -> dict:
    start_time = samples[0].timestamp
    end_time = samples[-1].timestamp
    elapsed_seconds = max(0.0, (end_time - start_time).total_seconds())
    distance_m = max(sample.distance_m for sample in samples) - min(
        sample.distance_m for sample in samples
    )
    intervals: list[tuple[RideSample, float]] = []
    gaps_over_one_second = 0
    non_increasing_intervals = 0
    for previous, current in zip(samples, samples[1:]):
        seconds = (current.timestamp - previous.timestamp).total_seconds()
        if seconds <= 0:
            non_increasing_intervals += 1
            continue
        if seconds > 1:
            gaps_over_one_second += 1
        intervals.append((current, seconds))

    moving_seconds = sum(
        seconds
        for sample, seconds in intervals
        if sample.speed_ms >= moving_speed_threshold_ms
    )
    weighted_speed = sum(sample.speed_ms * seconds for sample, seconds in intervals)
    moving_weighted_speed = sum(
        sample.speed_ms * seconds
        for sample, seconds in intervals
        if sample.speed_ms >= moving_speed_threshold_ms
    )
    interval_seconds = sum(seconds for _, seconds in intervals)
    weighted_power = sum(sample.power_w * seconds for sample, seconds in intervals)
    elevation_gain = sum(
        max(0.0, current.altitude_m - previous.altitude_m)
        for previous, current in zip(samples, samples[1:])
    )
    elevation_loss = sum(
        max(0.0, previous.altitude_m - current.altitude_m)
        for previous, current in zip(samples, samples[1:])
    )
    valid_heart_rates = [
        sample.heart_rate_bpm for sample in samples if sample.heart_rate_bpm > 0
    ]
    valid_cadences = [
        sample.cadence_rpm for sample in samples if sample.cadence_rpm > 0
    ]
    power_time = {
        label: sum(
            seconds
            for sample, seconds in intervals
            if condition(sample.power_w)
        )
        for label, condition in POWER_BANDS
    }

    return {
        "start_time": start_time,
        "end_time": end_time,
        "elapsed_seconds": elapsed_seconds,
        "distance_km": distance_m / 1000,
        "moving_seconds": moving_seconds,
        "average_speed_kmh": (
            moving_weighted_speed / moving_seconds * 3.6 if moving_seconds else 0
        ),
        "elapsed_average_speed_kmh": (
            distance_m / elapsed_seconds * 3.6 if elapsed_seconds else 0
        ),
        "elevation_gain_m": elevation_gain,
        "elevation_loss_m": elevation_loss,
        "average_power_w": weighted_power / interval_seconds if interval_seconds else 0,
        "maximum_power_w": max(sample.power_w for sample in samples),
        "work_kj": weighted_power / 1000,
        "average_heart_rate_bpm": mean(valid_heart_rates) if valid_heart_rates else 0,
        "maximum_heart_rate_bpm": max(valid_heart_rates) if valid_heart_rates else 0,
        "average_cadence_rpm": mean(valid_cadences) if valid_cadences else 0,
        "maximum_cadence_rpm": max(valid_cadences) if valid_cadences else 0,
        "gaps_over_one_second": gaps_over_one_second,
        "non_increasing_intervals": non_increasing_intervals,
        "zero_heart_rate_samples": sum(
            sample.heart_rate_bpm == 0 for sample in samples
        ),
        "zero_cadence_samples": sum(sample.cadence_rpm == 0 for sample in samples),
        "power_time": power_time,
    }


def build_html(
    samples: Sequence[RideSample],
    metrics: dict,
    moving_speed_threshold_ms: float,
) -> str:
    start_time = metrics["start_time"]
    start_label = start_time.strftime("%d %b %Y · %H:%M")
    if start_time.utcoffset() is not None:
        start_label += f" {start_time.tzname() or 'UTC'}"
    start = samples[0].timestamp

    def elapsed_points(attribute: str, omit_zero: bool = False) -> list[tuple[float, float]]:
        result = []
        for sample in samples:
            value = float(getattr(sample, attribute))
            if omit_zero and value <= 0:
                continue
            x_value = (sample.timestamp - start).total_seconds() / 60
            result.append((x_value, value))
        return result

    elevation_points = [
        (sample.distance_m / 1000, sample.altitude_m) for sample in samples
    ]
    power_categories = [label for label, _ in POWER_BANDS]
    power_values = [metrics["power_time"][label] for label in power_categories]

    cards = [
        ("Distance", f'{metrics["distance_km"]:.2f}', "km"),
        ("Moving time", format_duration(metrics["moving_seconds"]), ""),
        ("Avg moving speed", f'{metrics["average_speed_kmh"]:.1f}', "km/h"),
        ("Elevation gain", f'{metrics["elevation_gain_m"]:.0f}', "m"),
        ("Avg power", f'{metrics["average_power_w"]:.0f}', "W"),
        ("Work", f'{metrics["work_kj"]:.0f}', "kJ"),
        ("Avg heart rate", f'{metrics["average_heart_rate_bpm"]:.0f}', "bpm"),
        ("Avg cadence", f'{metrics["average_cadence_rpm"]:.0f}', "rpm"),
    ]
    metric_cards = "".join(
        '<article class="metric-card">'
        f'<div class="metric-label">{html.escape(label)}</div>'
        f'<div class="metric-value">{html.escape(value)}'
        f'<span>{html.escape(unit)}</span></div></article>'
        for label, value, unit in cards
    )
    chart_cards = [
        (
            "Elevation profile",
            line_chart("Altitude by distance", elevation_points, "Distance (km)", "Altitude (m)", "#55e6c1"),
            "wide",
        ),
        (
            "Speed",
            line_chart(
                "Speed over ride time",
                [
                    (x_value, y_value * 3.6)
                    for x_value, y_value in elapsed_points("speed_ms")
                ],
                "Elapsed time (min)",
                "Speed (km/h)",
                "#6da8ff",
            ),
            "",
        ),
        (
            "Heart rate",
            line_chart("Heart rate over ride time", elapsed_points("heart_rate_bpm", True), "Elapsed time (min)", "Heart rate (bpm)", "#ff7285"),
            "",
        ),
        (
            "Power",
            line_chart("Power over ride time", elapsed_points("power_w"), "Elapsed time (min)", "Power (W)", "#b18cff"),
            "",
        ),
        (
            "Cadence",
            line_chart("Cadence over ride time", elapsed_points("cadence_rpm", True), "Elapsed time (min)", "Cadence (rpm)", "#f5bd63"),
            "",
        ),
        (
            "Time in power bands",
            bar_chart("Power distribution", power_categories, power_values),
            "wide",
        ),
        ("GPS route", route_chart(samples), "wide"),
    ]
    chart_markup = "".join(
        f'<article class="chart-card {size}"><div class="card-heading">'
        f'<h2>{html.escape(title)}</h2></div>{chart}</article>'
        for title, chart, size in chart_cards
    )

    quality = (
        f'{len(samples):,} samples · {metrics["gaps_over_one_second"]} gaps over 1 sec · '
        f'{metrics["non_increasing_intervals"]} duplicate/non-increasing timestamps'
    )
    notes = (
        "Power bands are absolute watt ranges, not FTP zones. Zero heart-rate and "
        "cadence samples are excluded from their averages. Elevation gain/loss is "
        "calculated from raw sample-to-sample altitude and can be affected by GPS noise."
    )
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Ride report - {html.escape(start_label)}</title>
  <style>
    :root {{
      color-scheme: dark;
      --bg: #0c111b;
      --panel: #151d2b;
      --panel-soft: #192334;
      --line: #273448;
      --text: #eef4ff;
      --muted: #9aa9bd;
      --mint: #55e6c1;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--text);
      background: radial-gradient(ellipse at 85% 0%, #1a2c3b 0, transparent 38%), var(--bg);
      font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    main {{ width: min(1320px, calc(100% - 40px)); margin: 0 auto; padding: 48px 0 64px; }}
    .eyebrow {{ color: var(--mint); font-weight: 700; font-size: 12px; letter-spacing: .16em; }}
    h1 {{ margin: 10px 0 8px; font-size: clamp(32px, 5vw, 52px); letter-spacing: -.04em; }}
    .subtitle {{ color: var(--muted); margin: 0; }}
    .hero {{ display: flex; justify-content: space-between; align-items: end; gap: 20px; margin-bottom: 30px; }}
    .elapsed-pill {{ border: 1px solid var(--line); background: #111a27; border-radius: 999px; padding: 10px 16px; white-space: nowrap; color: var(--muted); }}
    .elapsed-pill strong {{ color: var(--text); margin-left: 6px; }}
    .metrics {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin: 24px 0 30px; }}
    .metric-card, .chart-card {{ background: linear-gradient(145deg, var(--panel-soft), var(--panel)); border: 1px solid var(--line); border-radius: 16px; }}
    .metric-card {{ padding: 18px 20px; min-height: 100px; }}
    .metric-label {{ color: var(--muted); font-size: 13px; }}
    .metric-value {{ margin-top: 8px; font-size: clamp(22px, 3vw, 30px); font-weight: 700; letter-spacing: -.03em; }}
    .metric-value span {{ color: var(--muted); font-size: 14px; font-weight: 500; margin-left: 6px; letter-spacing: 0; }}
    .section-title {{ margin: 38px 0 14px; font-size: 19px; }}
    .charts {{ display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }}
    .chart-card {{ padding: 17px 18px 12px; min-width: 0; overflow: hidden; }}
    .chart-card.wide {{ grid-column: 1 / -1; }}
    .card-heading h2 {{ margin: 0; font-size: 15px; font-weight: 650; }}
    svg {{ display: block; width: 100%; height: auto; overflow: visible; }}
    .svg-title {{ display: none; }}
    .grid {{ stroke: #2a3749; stroke-width: 1; }}
    .axis-tick, .axis-label {{ fill: #91a1b7; font: 11px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .bar {{ fill: #55e6c1; opacity: .84; }}
    .bar-value {{ fill: #cbd6e7; font: 10px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
    .route-label {{ fill: #aab8ca; font: 10px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; letter-spacing: .12em; }}
    .footer {{ margin-top: 18px; padding: 18px 20px; border: 1px solid var(--line); border-radius: 14px; background: #111a27; color: var(--muted); font-size: 13px; }}
    .footer strong {{ color: var(--text); }}
    @media (max-width: 760px) {{
      main {{ width: min(100% - 24px, 600px); padding-top: 28px; }}
      .hero {{ align-items: start; flex-direction: column; }}
      .metrics {{ grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }}
      .metric-card {{ padding: 14px; min-height: 88px; }}
      .charts {{ grid-template-columns: 1fr; }}
      .chart-card.wide {{ grid-column: auto; }}
    }}
  </style>
</head>
<body>
  <main>
    <header class="hero">
      <div>
        <div class="eyebrow">ROAD RIDE · PERFORMANCE REPORT</div>
        <h1>Your ride, at a glance.</h1>
        <p class="subtitle">{html.escape(start_label)} · {html.escape(format_duration(metrics["elapsed_seconds"]))} elapsed</p>
      </div>
      <div class="elapsed-pill">Elapsed<strong>{html.escape(format_duration(metrics["elapsed_seconds"]))}</strong></div>
    </header>
    <section class="metrics" aria-label="Ride summary">{metric_cards}</section>
    <h2 class="section-title">Ride details</h2>
    <section class="charts" aria-label="Ride charts">{chart_markup}</section>
    <aside class="footer">
      <strong>Recording:</strong> {html.escape(quality)}<br>
      <strong>Notes:</strong> {html.escape(notes)} Average speed uses samples at or above
      {moving_speed_threshold_ms:.1f} m/s for moving time; elapsed average uses total distance and elapsed time.
    </aside>
  </main>
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a self-contained HTML cycling dashboard from a ride CSV."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=base_dir / "../data/processed/ride_001_clean.csv",
        help="Input CSV (default: data.csv beside this script)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=base_dir / "../reports/ride_report.html",
        help="Output HTML report (default: ride_report.html beside this script)",
    )
    parser.add_argument(
        "--moving-speed-threshold",
        type=float,
        default=1.0,
        help="Minimum speed in m/s counted as moving (default: 1.0)",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="Open the finished report in your default browser",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.moving_speed_threshold < 0:
        raise SystemExit("--moving-speed-threshold must be non-negative")
    try:
        samples = load_samples(args.csv)
        metrics = analyze(samples, args.moving_speed_threshold)
        report = build_html(samples, metrics, args.moving_speed_threshold)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(report, encoding="utf-8")
    except (OSError, ValueError) as error:
        raise SystemExit(f"Could not create ride report: {error}") from error

    print(f"Created {args.output.resolve()}")
    print(
        f'{metrics["distance_km"]:.2f} km · '
        f'{format_duration(metrics["elapsed_seconds"])} elapsed · '
        f'{metrics["elevation_gain_m"]:.0f} m ascent'
    )
    if args.open:
        webbrowser.open(args.output.resolve().as_uri())


if __name__ == "__main__":
    main()
