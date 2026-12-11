"""Tests for universal run loaders (ds-eval, promptfoo, JSONL, simple JSON, multi-trial)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from prompt_regress.loaders import load_run


def test_load_prompt_shortcut_attaches_prompt_text():
    root = Path(__file__).resolve().parents[1]
    art = load_run(root / "prompts" / "v12.md")
    assert art.label == "v12"
    assert art.source_format == "json-list"
    assert art.case_count == 16
    assert art.prompt_text is not None
    assert "design system" in art.prompt_text.lower()


def test_load_ds_eval_report_json(tmp_path: Path):
    report = {
        "run_id": "sonnet-v2",
        "model": "claude-sonnet",
        "design_system": {"name": "Pulse UI", "version": "2.0"},
        "aggregates": {"ds_compliance": 85.0},
        "cases": [
            {
                "id": "component-button-001",
                "title": "Primary button",
                "category": "component",
                "scores": {"ds_compliance": 95.0, "accessibility": 100.0, "overall": 92.5},
                "graders": [
                    {"name": "ds_compliance", "passed": True, "score": 95.0, "reasoning": "all tokens matched"},
                    {"name": "visual", "passed": False, "details": {"skipped": True}},
                ],
                "generation": {"input_tokens": 800, "output_tokens": 420, "cost_usd": 0.012, "latency_ms": 1450},
            }
        ],
    }
    p = tmp_path / "report.json"
    p.write_text(json.dumps(report), encoding="utf-8")
    art = load_run(p)
    assert art.source_format == "ds-eval"
    assert art.label == "sonnet-v2"
    assert art.model == "claude-sonnet"
    c = art.cases["component-button-001"]
    assert c.passed is True
    assert c.score == 92.5
    assert c.tokens == 1220
    assert c.cost_usd == pytest.approx(0.012)
    assert c.latency_ms == 1450.0
    assert c.metrics["accessibility"] == 100.0


def test_load_ds_eval_directory_without_report_json(tmp_path: Path):
    run_dir = tmp_path / "fixture-run"
    cdir = run_dir / "a11y-labels-001"
    cdir.mkdir(parents=True)
    (cdir / "prompt.md").write_text("Use accessible Label components.\n", encoding="utf-8")
    (cdir / "result.json").write_text(
        json.dumps(
            {
                "id": "a11y-labels-001",
                "category": "accessibility",
                "scores": {"overall": 88.0, "ds_compliance": 90.0},
                "graders": [{"name": "ds_compliance", "passed": True, "reasoning": "ok"}],
            }
        ),
        encoding="utf-8",
    )
    art = load_run(run_dir)
    assert art.source_format == "ds-eval-dir"
    assert art.case_count == 1
    assert art.prompt_text and "Label" in art.prompt_text


def test_load_promptfoo_json(tmp_path: Path):
    pf = {
        "timestamp": "2026-10-01T12:00:00Z",
        "results": {
            "results": [
                {
                    "testIdx": 0,
                    "prompt": {"raw": "Answer concisely using tokens."},
                    "provider": {"id": "openai:gpt-5"},
                    "vars": {"id": "card-001", "category": "components"},
                    "success": True,
                    "score": 0.92,
                    "cost": 0.004,
                    "latencyMs": 820,
                    "response": {"tokenUsage": {"total": 610}},
                    "gradingResult": {"reason": "All assertions passed"},
                }
            ]
        },
    }
    p = tmp_path / "pf.json"
    p.write_text(json.dumps(pf), encoding="utf-8")
    art = load_run(p)
    assert art.source_format == "promptfoo"
    assert art.model == "openai:gpt-5"
    assert art.prompt_text == "Answer concisely using tokens."
    c = art.cases["card-001"]
    assert c.passed is True
    assert c.score == 92.0
    assert c.tokens == 610
    assert c.note == "All assertions passed"


def test_load_jsonl_and_multi_trial_grouping(tmp_path: Path):
    rows = [
        {"id": "modal-001", "pass": True, "score": 90, "tokens": 500},
        {"id": "modal-001", "pass": False, "score": 50, "tokens": 600, "note": "raw div"},
        {"id": "modal-001", "pass": True, "score": 88, "tokens": 520},
    ]
    p = tmp_path / "eval.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    art = load_run(p)
    assert art.source_format == "jsonl"
    assert art.case_count == 1
    c = art.cases["modal-001"]
    assert c.trial_count == 3
    assert c.is_flaky is True
    assert c.pass_rate == pytest.approx(2 / 3)
    assert c.passed is True
    assert c.score == pytest.approx(76.0)
