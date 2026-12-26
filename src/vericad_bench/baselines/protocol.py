"""Predictor protocol for deterministic, OCR, and open-VLM baselines.

To plug in an open VLM (for example Pixtral or Qwen-VL), implement a class
matching BaselinePredictor and pass it to the evaluation loop in
bench/drawing_structure/run.py.
"""

from __future__ import annotations

from typing import Protocol

from vericad_bench.schema import DrawingRecord, PredictorInput


class BaselinePredictor(Protocol):
    """Protocol shared by all benchmark baselines (CPU or VLM)."""

    name: str

    def is_available(self) -> bool:
        """Return True if required runtime binaries/models are present."""
        ...

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        """Extract structured CAD fields and BOM consistency defects for one sheet."""
        ...
