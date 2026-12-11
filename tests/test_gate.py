"""Tests for CI regression gate policies."""

from __future__ import annotations

from pathlib import Path

from prompt_regress.compare import compare_runs
from prompt_regress.gate import evaluate_gate
from prompt_regress.loaders import load_run
from prompt_regress.models import CaseResult, GatePolicy, RunArtifact


def test_gate_fails_on_v12_to_v13_zero_regressions():
    root = Path(__file__).resolve().parents[1]
    rep = compare_runs(load_run(root / "prompts" / "v12.md"), load_run(root / "prompts" / "v13.md"))
    res = evaluate_gate(rep, GatePolicy(max_regressions=0))
    assert res.passed is False
    assert any(v.rule == "max_regressions" for v in res.violations)


def test_gate_passes_when_within_budget():
    root = Path(__file__).resolve().parents[1]
    rep = compare_runs(load_run(root / "prompts" / "v12.md"), load_run(root / "prompts" / "v13.md"))
    res = evaluate_gate(rep, GatePolicy(max_regressions=2, max_token_increase_pct=5.0, min_pass_rate=80.0))
    assert res.passed is True
    assert res.violations == []


def test_gate_catches_token_cost_and_latency_bloating():
    b = RunArtifact(
        label="b",
        source_format="test",
        cases={"c1": CaseResult("c1", True, 90, tokens=1000, cost_usd=0.01, latency_ms=500)},
    )
    a = RunArtifact(
        label="a",
        source_format="test",
        cases={"c1": CaseResult("c1", True, 92, tokens=1500, cost_usd=0.02, latency_ms=900)},
    )
    rep = compare_runs(b, a)
    res = evaluate_gate(
        rep,
        GatePolicy(
            max_regressions=0,
            max_token_increase_pct=20.0,
            max_cost_increase_pct=25.0,
            max_latency_increase_pct=30.0,
        ),
    )
    assert res.passed is False
    rules = {v.rule for v in res.violations}
    assert rules == {"max_token_increase_pct", "max_cost_increase_pct", "max_latency_increase_pct"}
