import csv
from pathlib import Path


# input_path = Path(__file__).with_name("data/staging/ride_001.csv")
# output_path = Path(__file__).with_name("data/processed/ride_001_clean.csv")

base_dir = Path(__file__).resolve().parent
input_path = base_dir / "../../data/staging/ride_001.csv"
output_path = base_dir / "../../data/processed/ride_001_clean.csv"

with input_path.open("r", newline="", encoding="utf-8") as source:
    reader = csv.reader(source)
    with output_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.writer(output)
        header = next(reader, None)
        if header is not None:
            writer.writerow(["sampleID", *header])
            for row_id, row in enumerate(reader, start=1):
                writer.writerow([row_id, *row])
