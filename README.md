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
python3 fit_to_csv.py path/to/activity.fit
```

This creates `ride_001.csv` in the current directory. Choose a different output
path with `--output`, for example `python3 fit_to_csv.py activity.fit --output
data/staging/ride_001.csv`. The CSV contains timestamp, GPS, altitude, distance,
speed, heart rate, cadence, and power fields; unavailable optional sensor values
are written as `0`.