from pathlib import Path
import sys
from typing import Generator

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


@pytest.fixture(scope="session")
def test_env(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("geosense_test")
    db_file = base / "test_geosense.db"
    storage_dir = base / "storage"
    artifact_dir = base / "artifacts"
    chroma_dir = base / "chroma"
    storage_dir.mkdir(parents=True, exist_ok=True)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    chroma_dir.mkdir(parents=True, exist_ok=True)
    return {"db_file": db_file, "storage": storage_dir, "artifacts": artifact_dir, "chroma": chroma_dir}


@pytest.fixture(scope="session")
def client(test_env: dict[str, Path]) -> Generator[TestClient, None, None]:
    import os

    os.environ["APP_ENV"] = "test"
    os.environ["DATABASE_URL"] = f"sqlite:///{test_env['db_file'].as_posix()}"
    os.environ["LOCAL_STORAGE_PATH"] = str(test_env["storage"])
    os.environ["MODEL_ARTIFACT_PATH"] = str(test_env["artifacts"])
    os.environ["CHROMA_PERSIST_DIRECTORY"] = str(test_env["chroma"])
    os.environ["JWT_SECRET_KEY"] = "pytest-secret-key-for-geosense-testing-32bytes"
    os.environ["GEE_ENABLED"] = "false"
    os.environ["OPENAQ_ENABLED"] = "false"
    os.environ["CDS_ENABLED"] = "false"
    os.environ["GROQ_ENABLED"] = "false"
    os.environ["DEMO_MODE"] = "true"

    from app.core.config import get_settings
    from app.core.database import Base, reset_engine
    from app.services.sample_data import seed_demonstration_data

    get_settings.cache_clear()
    reset_engine(os.environ["DATABASE_URL"])

    from app.core import database as db_mod
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=db_mod.engine)
    db = db_mod.SessionLocal()
    try:
        seed_demonstration_data(db, include_demo_users=True)
    finally:
        db.close()

    from app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        yield tc


@pytest.fixture(scope="session")
def auth_headers(client: TestClient) -> dict[str, dict[str, str]]:
    def _login(email: str, password: str) -> dict[str, str]:
        resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert resp.status_code == 200, resp.text
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return {
        "admin": _login("admin@geosense.ai", "AdminGeoSense#2026"),
        "researcher": _login("demo@geosense.ai", "DemoGeoSense#2026"),
        "viewer": _login("viewer@geosense.ai", "ViewerGeoSense#2026"),
    }
