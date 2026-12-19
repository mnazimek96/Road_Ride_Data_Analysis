#!/usr/bin/env python3
"""Convert FIT activity record messages to the rideData CSV schema."""

from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fitparse import FitFile
from fitparse.utils import FitParseError


CSV_COLUMNS = (
    "timestamp",
    "lat",
    "lon",
    "altitude_m",
    "distance_m",
    "speed_ms",
    "heart_rate_bpm",
    "cadence_rpm",
    "power_w",
)


def get_value(fields: dict[str, Any], *names: str, default: Any = 0) -> Any:
    """Return the first present, non-empty FIT field value."""
    for name in names:
        value = fields.get(name)
        if value is not None:
            return value
    return default


def position_degrees(value: Any) -> float:
    """Convert FIT's signed 32-bit semicircle position to decimal degrees."""
    return float(value) * 180.0 / (2**31)


def format_timestamp(value: datetime) -> str:
    """Write all FIT timestamps as ISO-8601 UTC strings."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace(
        "+00:00", "Z"
    )


def convert_fit_to_csv(input_path: Path, output_path: Path) -> int:
    """Convert record messages, returning the number of CSV rows written."""
    fit_file = FitFile(str(input_path))
    fit_file.parse()
    row_count = 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        for message in fit_file.get_messages("record"):
            fields = {field.name: field.value for field in message.fields}
            timestamp = fields.get("timestamp")
            if timestamp is None:
                continue

            writer.writerow(
                {
                    "timestamp": format_timestamp(timestamp),
                    "lat": position_degrees(get_value(fields, "position_lat")),
                    "lon": position_degrees(get_value(fields, "position_long")),
                    "altitude_m": get_value(
                        fields, "enhanced_altitude", "altitude"
                    ),
                    "distance_m": get_value(fields, "distance"),
                    "speed_ms": get_value(fields, "enhanced_speed", "speed"),
                    "heart_rate_bpm": get_value(fields, "heart_rate"),
                    "cadence_rpm": get_value(fields, "cadence"),
                    "power_w": get_value(fields, "power"),
                }
            )
            row_count += 1

    if row_count == 0:
        output_path.unlink(missing_ok=True)
        raise ValueError("The FIT file contains no timestamped record messages.")
    return row_count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a cycling FIT file to rideData-compatible CSV."
    )
    parser.add_argument("fit_file", type=Path, help="Input .fit activity file")
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=Path("../../data/staging/ride_001.csv"),
        help="Output CSV path (default: ride_001.csv in the current directory)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.fit_file.is_file():
        print(f"Input FIT file not found: {args.fit_file}", file=sys.stderr)
        return 2
    if args.fit_file.resolve() == args.output.resolve():
        print("Input and output paths must be different.", file=sys.stderr)
        return 2

    try:
        count = convert_fit_to_csv(args.fit_file, args.output)
    except (OSError, FitParseError, ValueError) as error:
        print(f"Could not convert {args.fit_file}: {error}", file=sys.stderr)
        return 1

    print(f"Wrote {count:,} ride records to {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
