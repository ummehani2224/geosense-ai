from collections.abc import Generator
from typing import Any

from sqlalchemy import Text, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.types import TypeDecorator

from app.core.config import get_settings

try:
    from geoalchemy2 import Geometry as PostGISGeometry
except Exception:  # pragma: no cover
    PostGISGeometry = None


class SpatialGeometry(TypeDecorator):
    """Dialect-aware spatial column: PostGIS GEOMETRY on PostgreSQL, WKT TEXT on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, geometry_type: str = "GEOMETRY", srid: int = 4326) -> None:
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql" and PostGISGeometry is not None:
            return dialect.type_descriptor(
                PostGISGeometry(geometry_type=self.geometry_type, srid=self.srid, spatial_index=True)
            )
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            return value
        if hasattr(value, "wkt"):
            if dialect.name == "postgresql":
                return f"SRID={self.srid};{value.wkt}"
            return value.wkt
        return str(value)

    def process_result_value(self, value: Any, dialect: Any) -> Any:
        if value is None:
            return None
        if dialect.name == "postgresql" and not isinstance(value, str):
            try:
                from geoalchemy2.shape import to_shape

                return to_shape(value).wkt
            except Exception:
                return str(value)
        return value


class Base(DeclarativeBase):
    pass


def _build_engine():
    settings = get_settings()
    connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}
    return create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        future=True,
        connect_args=connect_args,
    )


engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def reset_engine(database_url: str | None = None) -> None:
    """Rebind engine and SessionLocal (useful for tests)."""
    global engine, SessionLocal
    url = database_url or get_settings().DATABASE_URL
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    engine = create_engine(url, pool_pre_ping=True, future=True, connect_args=connect_args)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> dict[str, Any]:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            dialect = conn.dialect.name
            postgis_version = None
            if dialect == "postgresql":
                try:
                    postgis_version = conn.execute(text("SELECT PostGIS_Version()")).scalar()
                except Exception:
                    postgis_version = "extension_unavailable"
            return {
                "connected": True,
                "dialect": dialect,
                "postgis_version": postgis_version,
            }
    except Exception as exc:
        return {"connected": False, "error": str(exc)}
