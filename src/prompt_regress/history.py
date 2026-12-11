"""Multi-run timeline and chronically brittle case detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .loaders import load_run
from .models import RunArtifact


def _natural_key(path: Path) -> list[int | str]:
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", path.name)]


@dataclass
class RunPoint:
    label: str
    case_count: int
    pass_count: int
    pass_rate: float
    mean_score: float
    total_tokens: int
    total_cost_usd: float


@dataclass
class BrittleCase:
    id: str
    flips: int
    runs_seen: int
    pass_count: int
    min_score: float
    max_score: float
    latest_passed: bool


@dataclass
class HistoryReport:
    points: list[RunPoint] = field(default_factory=list)
    brittle_cases: list[BrittleCase] = field(default_factory=list)


def discover_runs(paths: list[Path]) -> list[Path]:
    """Expand directories into sorted run files/subdirectories."""
    found: list[Path] = []
    for p in paths:
        if p.is_dir():
            if (p / "report.json").exists() or any(p.glob("*/result.json")):
                found.append(p)
                continue
            children = sorted(p.iterdir(), key=_natural_key)
            for child in children:
                if child.name.startswith("."):
                    continue
                if child.is_file() and child.suffix.lower() in (".json", ".jsonl"):
                    found.append(child)
                elif child.is_dir() and ((child / "report.json").exists() or any(child.glob("*/result.json"))):
                    found.append(child)
        else:
            found.append(p)
    return found


def analyze_history(runs: list[RunArtifact]) -> HistoryReport:
    points: list[RunPoint] = []
    case_history: dict[str, list[tuple[bool, float]]] = {}

    for run in runs:
        points.append(
            RunPoint(
                label=run.label,
                case_count=run.case_count,
                pass_count=run.pass_count,
                pass_rate=run.pass_rate,
                mean_score=round(run.mean_score, 2),
                total_tokens=run.total_tokens,
                total_cost_usd=round(run.total_cost_usd, 6),
            )
        )
        for cid, case in run.cases.items():
            case_history.setdefault(cid, []).append((case.passed, case.score))

    brittle: list[BrittleCase] = []
    for cid, seq in case_history.items():
        if len(seq) < 2:
            continue
        flips = sum(1 for i in range(1, len(seq)) if seq[i][0] != seq[i - 1][0])
        scores = [s for _, s in seq]
        spread = max(scores) - min(scores)
        if flips > 0 or spread >= 15.0:
            brittle.append(
                BrittleCase(
                    id=cid,
                    flips=flips,
                    runs_seen=len(seq),
                    pass_count=sum(1 for ok, _ in seq if ok),
                    min_score=min(scores),
                    max_score=max(scores),
                    latest_passed=seq[-1][0],
                )
            )
    brittle.sort(key=lambda b: (-b.flips, -(b.max_score - b.min_score), b.id))
    return HistoryReport(points=points, brittle_cases=brittle)


def load_history(paths: list[Path]) -> HistoryReport:
    run_paths = discover_runs(paths)
    artifacts = [load_run(p) for p in run_paths]
    return analyze_history(artifacts)
