"""Tests for diff classification, silent regression detection, flakiness, and categories."""

from __future__ import annotations

from pathlib import Path

from prompt_regress.compare import compare_runs
from prompt_regress.loaders import load_run
from prompt_regress.models import CaseResult, RunArtifact, TrialResult


def test_fixture_v12_to_v13_detects_silent_regression():
    root = Path(__file__).resolve().parents[1]
    b = load_run(root / "prompts" / "v12.md")
    a = load_run(root / "prompts" / "v13.md")
    rep = compare_runs(b, a, threshold=10.0)
    assert len(rep.improved) == 6
    assert len(rep.regressed) == 2
    assert len(rep.unchanged) == 8
    assert rep.mean_score_delta > 0
    assert rep.silent_regression is True
    assert rep.prompt_diff is not None
    assert rep.prompt_diff.lines_added > 0
    assert {c.id for c in rep.regressed} == {"delete-007", "profile-012"}


def test_multi_trial_flaky_vs_confirmed_regression():
    before = RunArtifact(
        label="before",
        source_format="test",
        cases={
            "noisy": CaseResult(
                id="noisy",
                passed=True,
                score=72.0,
                trials=[TrialResult(True, 80), TrialResult(True, 80), TrialResult(False, 56)],
            ),
            "broken": CaseResult(
                id="broken",
                passed=True,
                score=92.0,
                trials=[TrialResult(True, 92), TrialResult(True, 92), TrialResult(True, 92), TrialResult(True, 92)],
            ),
        },
    )
    after = RunArtifact(
        label="after",
        source_format="test",
        cases={
            "noisy": CaseResult(
                id="noisy",
                passed=False,
                score=66.0,
                trials=[TrialResult(True, 80), TrialResult(False, 58), TrialResult(False, 60)],
            ),
            "broken": CaseResult(
                id="broken",
                passed=False,
                score=40.0,
                trials=[TrialResult(False, 40), TrialResult(False, 40), TrialResult(False, 40), TrialResult(False, 40)],
            ),
        },
    )
    rep = compare_runs(before, after, threshold=10.0)
    by_id = {c.id: c for c in rep.cases}
    assert by_id["noisy"].status == "flaky"
    assert by_id["broken"].status == "regressed"


def test_added_and_removed_cases_non_strict():
    b = RunArtifact(
        label="b",
        source_format="test",
        cases={"c1": CaseResult("c1", True, 90), "old": CaseResult("old", True, 80)},
    )
    a = RunArtifact(
        label="a",
        source_format="test",
        cases={"c1": CaseResult("c1", True, 91), "new": CaseResult("new", True, 85)},
    )
    rep = compare_runs(b, a)
    assert [c.id for c in rep.added] == ["new"]
    assert [c.id for c in rep.removed] == ["old"]
    assert [c.id for c in rep.unchanged] == ["c1"]
