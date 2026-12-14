"""CLI script to ingest the curated verified public environmental corpus into ChromaDB & SQL metadata tables."""

import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.rag.ingestion import seed_default_knowledge_base


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        summary = seed_default_knowledge_base(db)
        print(json.dumps(summary, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
