"""Batch fine-grid inference entry points."""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.downscaling import run_fine_grid_inference  # noqa: E402, F401
from app.ml.forecasting import generate_multi_horizon_forecast  # noqa: E402, F401
from app.ml.hotspots import detect_spatial_hotspots  # noqa: E402, F401
