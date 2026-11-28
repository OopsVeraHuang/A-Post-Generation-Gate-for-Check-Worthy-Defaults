"""Post-generation output gate; experimental, English-first."""

__version__ = "0.1.0"

from .engine import Gate
from .models import Case, Claim, Evidence, GateError, Verification

__all__ = ["Gate", "Case", "Claim", "Evidence", "GateError", "Verification"]
