"""Baseline predictors for the synthetic CAD drawing-to-structure benchmark."""

from __future__ import annotations

from vericad_bench.baselines.deterministic_pdf import DeterministicPdfBaseline
from vericad_bench.baselines.ocr_tesseract import TesseractOcrBaseline
from vericad_bench.baselines.protocol import BaselinePredictor

__all__ = [
    "BaselinePredictor",
    "DeterministicPdfBaseline",
    "TesseractOcrBaseline",
]
