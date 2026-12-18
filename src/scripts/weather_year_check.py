"""
How different was a calendar year's weather from the typical-year file that
the models were run with?

Measured energy use belongs to a real year, while district models usually run
with a typical-year file. This script compares heating and cooling degree
days (base 18.3 C, 65 F) of:

  - the typical-year EPW the models used (--epw),
  - the hourly observations of a nearby airport station in the measured year
    (NOAA Integrated Surface Database, --isd-csv, as downloaded from
    https://www.ncei.noaa.gov/access/services/data/v1?dataset=global-hourly&stations=<id>
    &startDate=<year>-01-01&endDate=<year>-12-31&dataTypes=TMP&format=csv), and
  - the typical-year EPW of that same airport station (--station-epw), so the
    year is compared with a typical year at one place.

Usage:
    python scripts/weather_year_check.py --epw <models' TMYx.epw> --isd-csv <observations.csv> \
        --station-epw <airport TMYx.epw> --year 2019 --out weather_year.json
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

BASE_C = 18.3


def degree_days(daily_means):
    hdd = sum(max(0.0, BASE_C - t) for t in daily_means)
    cdd = sum(max(0.0, t - BASE_C) for t in daily_means)
    return {"days": len(daily_means), "hdd_18_3": round(hdd, 0), "cdd_18_3": round(cdd, 0),
            "mean_temperature_c": round(sum(daily_means) / len(daily_means), 2)}


def epw_daily(path):
    days = defaultdict(list)
    with open(path, encoding="latin-1") as f:
        for i, line in enumerate(f):
            if i < 8:
                continue
            p = line.split(",")
            days[(int(p[1]), int(p[2]))].append(float(p[6]))  # month, day, dry-bulb
    return [sum(v) / len(v) for _, v in sorted(days.items())]


def isd_daily(path, year):
    """Daily mean of hourly means; ISD temperature is tenths of a degree C with a quality flag."""
    hours = defaultdict(list)
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            value, _, flag = row["TMP"].partition(",")
            if value in ("+9999", "9999") or flag in ("2", "3", "6", "7") or not row["DATE"].startswith(str(year)):
                continue
            hours[row["DATE"][:13]].append(int(value) / 10.0)
    days = defaultdict(list)
    for hour, values in hours.items():
        days[hour[:10]].append(sum(values) / len(values))
    # A day needs most of its hours to count.
    return [sum(v) / len(v) for _, v in sorted(days.items()) if len(v) >= 18], len(hours)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Degree days of a measured year against a typical-year weather file")
    ap.add_argument("--epw", type=Path, required=True, help="typical-year file the models used")
    ap.add_argument("--isd-csv", type=Path, required=True, help="NOAA ISD hourly observations of the measured year")
    ap.add_argument("--station-epw", type=Path, required=True, help="typical-year file of the ISD station")
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)

    observed, hours = isd_daily(a.isd_csv, a.year)
    model = degree_days(epw_daily(a.epw))
    station_typical = degree_days(epw_daily(a.station_epw))
    station_year = degree_days(observed)
    scale = 365.0 / station_year["days"]  # a few days may lack observations
    out = {
        "base_temperature_c": BASE_C, "year": a.year,
        "models_weather_file": {"file": a.epw.name, **model},
        "station_typical_year": {"file": a.station_epw.name, **station_typical},
        "station_observed_year": {"file": a.isd_csv.name, "hours_with_observations": hours, **station_year,
                                  "hdd_scaled_to_365_days": round(station_year["hdd_18_3"] * scale, 0),
                                  "cdd_scaled_to_365_days": round(station_year["cdd_18_3"] * scale, 0)},
        "observed_year_vs_station_typical_pct": {
            "hdd": round(100 * (station_year["hdd_18_3"] * scale / station_typical["hdd_18_3"] - 1), 1),
            "cdd": round(100 * (station_year["cdd_18_3"] * scale / station_typical["cdd_18_3"] - 1), 1)},
    }
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
