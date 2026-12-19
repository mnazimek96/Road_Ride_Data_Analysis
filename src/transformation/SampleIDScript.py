import csv
from pathlib import Path
import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fitparse import FitFile
from fitparse.utils import FitParseError

# input_path = Path(__file__).with_name("data/staging/ride_001.csv")
# output_path = Path(__file__).with_name("data/processed/ride_001_clean.csv")

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a cycling FIT file to rideData-compatible CSV."
    )
    parser.add_argument("csv", type=Path, help="Input .csv activity file")
    parser.add_argument(
        "output_csv",
        type=Path,
        help="Output CSV path (for example: data/staging/ride_001.csv)",
    )
    return parser.parse_args()

base_dir = Path(__file__).resolve().parent
input_path = base_dir / "../../data/staging/ride_001.csv"
output_path = base_dir / "../../data/processed/ride_001_clean.csv"

def main() -> int:
    args = parse_args()
    if not args.csv.is_file():
        print(f"Input CSV file not found: {args.csv}", file=sys.stderr)
        return 2
    if args.csv.resolve() == args.output_csv.resolve():
        print("Input and output paths must be different.", file=sys.stderr)
        return 2

    with args.csv.open("r", newline="", encoding="utf-8") as source:
        reader = csv.reader(source)
        with args.output_csv.open("w", newline="", encoding="utf-8") as output:
            writer = csv.writer(output)
            header = next(reader, None)
            if header is not None:
                writer.writerow(["sampleID", *header])
                for row_id, row in enumerate(reader, start=1):
                    writer.writerow([row_id, *row])

    return 0


if __name__ == "__main__":
    raise SystemExit(main())