"""Standalone training & optional PyTorch residual spatial model scaffold for GeoSense AI."""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.downscaling import (  # noqa: E402, F401
    InsufficientTrainingDataError,
    train_and_evaluate_downscaling_suite,
)
from app.ml.forecasting import train_forecast_models  # noqa: E402, F401


def build_optional_residual_mlp(input_dim: int):
    """Optional PyTorch residual MLP for hybrid spatial-temporal research (requires torch)."""
    try:
        import torch
        import torch.nn as nn
    except ImportError as exc:
        raise RuntimeError(
            "PyTorch is optional and not installed in the base venv. Install backend/requirements-full.txt."
        ) from exc

    class SpatialResidualNet(nn.Module):
        def __init__(self, d_in: int) -> None:
            super().__init__()
            self.net = nn.Sequential(
                nn.Linear(d_in, 64),
                nn.BatchNorm1d(64),
                nn.SiLU(),
                nn.Dropout(0.15),
                nn.Linear(64, 32),
                nn.SiLU(),
                nn.Linear(32, 1),
            )

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            return self.net(x).squeeze(-1)

    return SpatialResidualNet(input_dim)
