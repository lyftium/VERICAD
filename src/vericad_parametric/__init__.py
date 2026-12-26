"""Clean-room parametric CAD generator and deterministic STEP geometry verifier."""

from .spec import Constraints, Hole, PartSpec, Pocket, SpecError, load_spec
from .step_parser import StepParseError, parse_step
from .step_writer import generate_step, write_step
from .verifier import VerificationReport, Violation, verify_step_file, verify_step_text

__all__ = [
    "Constraints",
    "Hole",
    "PartSpec",
    "Pocket",
    "SpecError",
    "StepParseError",
    "VerificationReport",
    "Violation",
    "generate_step",
    "load_spec",
    "parse_step",
    "verify_step_file",
    "verify_step_text",
    "write_step",
]
