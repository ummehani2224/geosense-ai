"""Import the clearly labelled GeoSense AI Demonstration Mode sample dataset."""
import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.services.sample_data import seed_demonstration_data


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        manifest = seed_demonstration_data(db, include_demo_users=True)
        print(json.dumps(manifest, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
