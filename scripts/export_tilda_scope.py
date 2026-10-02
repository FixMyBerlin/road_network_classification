"""Export the TILDA bike infrastructure in a bounding box as scope CSV.

Downloads `bikelanes` from the TILDA export API and writes way_id,side,kind,category.
kind 'road' keeps the line in scope without an own partition: the infrastructure is
part of the carriageway.

usage: python scripts/export_tilda_scope.py minLon minLat maxLon maxLat data/tilda/<name>.csv
Needs TILDA_API_KEY in .env (see .env.example).
"""

import csv
import os
import sys
from pathlib import Path

import requests

EXPORT_URL = "https://tilda-geo.de/api/export/deutschland/bikelanes"
# short connectors, no surface of their own to rate
SKIPPED_CATEGORIES = {"crossing", "cyclewayLink"}


def api_key(root_path):
    key = os.environ.get("TILDA_API_KEY")
    env_path = root_path / ".env"
    if not key and env_path.is_file():
        for line in env_path.read_text().splitlines():
            if line.startswith("TILDA_API_KEY="):
                key = line.partition("=")[2].strip().strip('"').strip("'")
    if not key:
        sys.exit("TILDA_API_KEY is missing. Add it to .env (see .env.example).")
    return key


def scope_row(properties):
    """Map one TILDA bikelane to (way_id, side, kind, category), or None to skip it."""
    feature_id = properties.get("id") or ""
    category = properties.get("category") or ""
    parts = feature_id.split("/")
    if parts[0] != "way" or category in SKIPPED_CATEGORIES:
        return None
    side = parts[-1] if parts[-1] in ("left", "right") else "self"
    if "/sidewalk/" in feature_id:
        kind = "footway"
    elif category.startswith("sharedBusLane") or category == "cyclewayOnHighwayBetweenLanes":
        # a bus lane or a lane between car lanes looks like the carriageway
        kind = "road"
    elif category.startswith("cyclewayOnHighway"):
        # painted or protected lanes on the carriageway, drawn beside the centerline
        kind = "bike_lane"
    else:
        kind = "cycleway"
    return (int(parts[1]), side, kind, category)


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    min_lon, min_lat, max_lon, max_lat, output = sys.argv[1:]
    root_path = Path(__file__).resolve().parent.parent
    response = requests.get(
        EXPORT_URL,
        params={
            "minlon": min_lon,
            "minlat": min_lat,
            "maxlon": max_lon,
            "maxlat": max_lat,
            "format": "geojson",
            "apiKey": api_key(root_path),
        },
        timeout=300,
    )
    if response.status_code != 200:
        # do not print the request URL, it contains the key
        sys.exit(f"TILDA export failed with HTTP {response.status_code}. Check TILDA_API_KEY.")
    features = response.json()["features"]
    rows = sorted({row for f in features if (row := scope_row(f["properties"]))})
    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", newline="") as scope_file:
        writer = csv.writer(scope_file, lineterminator="\n")
        writer.writerow(["way_id", "side", "kind", "category"])
        writer.writerows(rows)
    print(f"{len(features)} TILDA bikelanes -> {len(rows)} scope rows in {output_path}")


if __name__ == "__main__":
    main()
