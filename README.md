# Road Ride Data Analysis

Generate a self-contained, responsive HTML dashboard from `data.csv`:

```bash
python3 visualize_ride.py --open
```

The report is saved as `ride_report.html` in the project folder. Use `--csv`
and `--output` to select different input and output paths. The script uses
only the Python standard library.

Convert a FIT activity file to the CSV format used by the ride analysis:

```bash
python3 -m pip install -r requirements.txt
python3 src/extraction/fit_to_csv.py path/to/activity.fit data/staging/ride_001.csv
```

Pass the output CSV path as the second argument. The CSV contains timestamp,
GPS, altitude, distance, speed, heart rate, cadence, and power fields;
unavailable optional sensor values are written as `0`.

Add a sequential `sampleID` column to a ride CSV:

```bash
python3 src/transformation/SampleIDScript.py \
  data/staging/ride_001.csv \
  data/processed/ride_001_clean.csv
```

`SampleIDScript.py` takes the input CSV first and the output CSV second. It
preserves the input columns and writes the new file with `sampleID` as its
first column.