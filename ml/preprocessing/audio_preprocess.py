"""Dataset-level preprocessing. Model input fitting lives in the backend so training and inference match."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.ai.audio_io import extract_features, fit_length, load_audio, peak_normalize, resample  # noqa: E402

__all__ = ["extract_features", "fit_length", "load_audio", "peak_normalize", "resample"]
