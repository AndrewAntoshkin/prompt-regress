"""Normalized data models for eval runs, diffs, gates, and history."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TrialResult:
    """Single stochastic execution of a case."""

    passed: bool
    score: float
    tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    note: str = ""
    metrics: dict[str, float] = field(default_factory=dict)


@dataclass
class CaseResult:
    """Normalized eval result for one test case (1 or N trials)."""

    id: str
    passed: bool
    score: float
    tokens: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    category: str = ""
    title: str = ""
    note: str = ""
    metrics: dict[str, float] = field(default_factory=dict)
    screenshot: str | None = None
    trials: list[TrialResult] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict, repr=False)

    @property
    def trial_count(self) -> int:
        return len(self.trials) if self.trials else 1

    @property
    def pass_rate(self) -> float:
        if not self.trials:
            return 1.0 if self.passed else 0.0
        return sum(1 for t in self.trials if t.passed) / len(self.trials)

    @property
    def is_flaky(self) -> bool:
        if len(self.trials) < 2:
            return False
        rate = self.pass_rate
        return 0.0 < rate < 1.0


@dataclass
class RunArtifact:
    """Normalized eval run loaded from any supported format."""

    label: str
    source_format: str
    cases: dict[str, CaseResult]
    prompt_path: str | None = None
    prompt_text: str | None = None
    model: str | None = None
    created_at: str | None = None
    source_path: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def case_count(self) -> int:
        return len(self.cases)

    @property
    def pass_count(self) -> int:
        return sum(1 for c in self.cases.values() if c.passed)

    @property
    def pass_rate(self) -> float:
        return (self.pass_count / self.case_count) if self.case_count else 0.0

    @property
    def mean_score(self) -> float:
        if not self.cases:
            return 0.0
        return sum(c.score for c in self.cases.values()) / len(self.cases)

    @property
    def total_tokens(self) -> int:
        return sum(c.tokens for c in self.cases.values())

    @property
    def total_cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.cases.values())

    @property
    def mean_latency_ms(self) -> float:
        vals = [c.latency_ms for c in self.cases.values() if c.latency_ms > 0]
        return (sum(vals) / len(vals)) if vals else 0.0


@dataclass
class PromptDiff:
    """Diff between two prompt files or text snapshots."""

    before_label: str
    after_label: str
    before_text: str
    after_text: str
    unified_diff: str
    lines_added: int
    lines_removed: int
    est_tokens_before: int
    est_tokens_after: int

    @property
    def est_token_delta(self) -> int:
        return self.est_tokens_after - self.est_tokens_before


@dataclass
class DiffCase:
    """Comparison of a single test case across two runs."""

    id: str
    status: str  # regressed | improved | flaky | unchanged | added | removed
    before: CaseResult | None
    after: CaseResult | None
    score_delta: float = 0.0
    token_delta: int = 0
    cost_delta: float = 0.0
    latency_delta: float = 0.0
    metric_deltas: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    reason: str = ""
    category: str = ""
    title: str = ""


@dataclass
class CategorySummary:
    """Aggregated regression metrics for one category/tag."""

    category: str
    total: int
    improved: int
    regressed: int
    flaky: int
    unchanged: int
    mean_score_before: float
    mean_score_after: float

    @property
    def mean_score_delta(self) -> float:
        return self.mean_score_after - self.mean_score_before


@dataclass
class DiffReport:
    """Complete diff report between a baseline run and a candidate run."""

    before: RunArtifact
    after: RunArtifact
    cases: list[DiffCase]
    threshold: float
    prompt_diff: PromptDiff | None = None
    categories: list[CategorySummary] = field(default_factory=list)
    metric_averages: dict[str, tuple[float, float, float]] = field(default_factory=dict)
    silent_regression: bool = False

    def by_status(self, status: str) -> list[DiffCase]:
        return [c for c in self.cases if c.status == status]

    @property
    def improved(self) -> list[DiffCase]:
        return self.by_status("improved")

    @property
    def regressed(self) -> list[DiffCase]:
        return self.by_status("regressed")

    @property
    def flaky(self) -> list[DiffCase]:
        return self.by_status("flaky")

    @property
    def unchanged(self) -> list[DiffCase]:
        return self.by_status("unchanged")

    @property
    def added(self) -> list[DiffCase]:
        return self.by_status("added")

    @property
    def removed(self) -> list[DiffCase]:
        return self.by_status("removed")

    @property
    def shared_count(self) -> int:
        return sum(1 for c in self.cases if c.before is not None and c.after is not None)

    @property
    def mean_score_delta(self) -> float:
        return self.after.mean_score - self.before.mean_score

    @property
    def pass_rate_delta(self) -> float:
        return self.after.pass_rate - self.before.pass_rate

    @property
    def token_delta(self) -> int:
        return self.after.total_tokens - self.before.total_tokens

    @property
    def token_delta_pct(self) -> float | None:
        if self.before.total_tokens <= 0:
            return None
        return (self.token_delta / self.before.total_tokens) * 100.0

    @property
    def cost_delta(self) -> float:
        return self.after.total_cost_usd - self.before.total_cost_usd

    @property
    def cost_delta_pct(self) -> float | None:
        if self.before.total_cost_usd <= 0:
            return None
        return (self.cost_delta / self.before.total_cost_usd) * 100.0

    @property
    def latency_delta(self) -> float:
        return self.after.mean_latency_ms - self.before.mean_latency_ms

    @property
    def latency_delta_pct(self) -> float | None:
        if self.before.mean_latency_ms <= 0:
            return None
        return (self.latency_delta / self.before.mean_latency_ms) * 100.0


@dataclass
class GatePolicy:
    """CI pass/fail budget thresholds."""

    max_regressions: int = 0
    max_pass_flips: int | None = None
    max_score_drop: float | None = None
    min_mean_score: float | None = None
    min_pass_rate: float | None = None
    max_token_increase_pct: float | None = None
    max_cost_increase_pct: float | None = None
    max_latency_increase_pct: float | None = None
    max_flaky: int | None = None


@dataclass
class GateViolation:
    rule: str
    message: str
    actual: str
    limit: str


@dataclass
class GateResult:
    passed: bool
    policy: GatePolicy
    violations: list[GateViolation] = field(default_factory=list)
