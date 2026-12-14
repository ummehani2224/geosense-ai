"""Feature engineering module re-exporting GeoSense AI downscaling covariates."""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.features import (  # noqa: E402, F401
    DOWNSCALING_FEATURES,
    build_matched_training_dataframe,
    encode_season,
    extract_station_static_covariates,
)
