"""Tests for multi-run history and brittle case detection."""

from __future__ import annotations

from prompt_regress.history import analyze_history
from prompt_regress.models import CaseResult, RunArtifact


def test_history_tracks_timeline_and_brittle_cases():
    r1 = RunArtifact("v1", "t", {"stable": CaseResult("stable", True, 90), "flapper": CaseResult("flapper", True, 85)})
    r2 = RunArtifact("v2", "t", {"stable": CaseResult("stable", True, 92), "flapper": CaseResult("flapper", False, 45)})
    r3 = RunArtifact("v3", "t", {"stable": CaseResult("stable", True, 91), "flapper": CaseResult("flapper", True, 88)})

    hist = analyze_history([r1, r2, r3])
    assert [p.label for p in hist.points] == ["v1", "v2", "v3"]
    assert len(hist.brittle_cases) == 1
    assert hist.brittle_cases[0].id == "flapper"
    assert hist.brittle_cases[0].flips == 2
    assert hist.brittle_cases[0].latest_passed is True
