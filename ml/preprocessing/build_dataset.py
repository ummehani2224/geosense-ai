"""Reproducible geospatial preprocessing CLI wrapper for GeoSense AI."""
import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import SessionLocal
from app.ml.features import build_matched_training_dataframe


def main() -> None:
    parser = argparse.ArgumentParser(description="Build versioned station-level matched NO2 training dataset.")
    parser.add_argument("--city-id", type=int, default=1)
    parser.add_argument("--pollutant", default="NO2")
    parser.add_argument("--output-csv", default="data/processed/matched_no2_dataset.csv")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        df, meta = build_matched_training_dataframe(db, city_id=args.city_id, pollutant=args.pollutant)
    finally:
        db.close()

    out = Path(args.output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    out.with_suffix(".manifest.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    print(f"Exported {len(df)} matched rows to {out}")


if __name__ == "__main__":
    main()
