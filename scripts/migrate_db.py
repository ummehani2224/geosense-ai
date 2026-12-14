"""Run Alembic database migrations (or create tables cleanly in SQLite dev mode)."""
from pathlib import Path
import subprocess
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.core.database import Base, engine
import app.models  # noqa: F401


def main() -> None:
    settings = get_settings()
    if settings.is_postgres:
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=str(BACKEND_DIR), check=True)
    else:
        Base.metadata.create_all(bind=engine)
    print(f"Database schema ready ({'PostgreSQL+PostGIS' if settings.is_postgres else 'SQLite local'}).")


if __name__ == "__main__":
    main()
