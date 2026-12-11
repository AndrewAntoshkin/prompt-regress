"""prompt-regress: Prompt & eval regression diffing and CI gating."""

from .compare import compare_runs
from .gate import evaluate_gate
from .history import analyze_history
from .loaders import load_run
from .models import (
    CaseResult,
    CategorySummary,
    DiffCase,
    DiffReport,
    GatePolicy,
    GateResult,
    PromptDiff,
    RunArtifact,
    TrialResult,
)

__version__ = "1.0.0"

__all__ = [
    "__version__",
    "CaseResult",
    "CategorySummary",
    "DiffCase",
    "DiffReport",
    "GatePolicy",
    "GateResult",
    "PromptDiff",
    "RunArtifact",
    "TrialResult",
    "analyze_history",
    "compare_runs",
    "evaluate_gate",
    "load_run",
]
