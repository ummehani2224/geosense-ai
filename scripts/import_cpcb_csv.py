"""Import an authorized historical CPCB CSV file into the GeoSense AI database."""
import argparse
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.integrations.cpcb_importer import import_cpcb_csv_bytes


def main() -> None:
    parser = argparse.ArgumentParser(description="Import validated CPCB station CSV data.")
    parser.add_argument("--csv", required=True, help="Path to CPCB CSV file")
    parser.add_argument("--city-id", type=int, required=True, help="Target city_id in database")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        result = import_cpcb_csv_bytes(db, Path(args.csv).read_bytes(), city_id=args.city_id)
        print(json.dumps(result, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
