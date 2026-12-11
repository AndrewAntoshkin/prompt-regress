"""Machine-readable JSON serialization for DiffReport, GateResult, and HistoryReport."""

from __future__ import annotations

import json
from typing import Any

from .history import HistoryReport
from .models import DiffReport, GateResult


def report_to_dict(report: DiffReport, gate: GateResult | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "before": {
            "label": report.before.label,
            "format": report.before.source_format,
            "model": report.before.model,
            "case_count": report.before.case_count,
            "pass_count": report.before.pass_count,
            "pass_rate": round(report.before.pass_rate, 4),
            "mean_score": round(report.before.mean_score, 2),
            "total_tokens": report.before.total_tokens,
            "total_cost_usd": round(report.before.total_cost_usd, 6),
            "mean_latency_ms": round(report.before.mean_latency_ms, 2),
        },
        "after": {
            "label": report.after.label,
            "format": report.after.source_format,
            "model": report.after.model,
            "case_count": report.after.case_count,
            "pass_count": report.after.pass_count,
            "pass_rate": round(report.after.pass_rate, 4),
            "mean_score": round(report.after.mean_score, 2),
            "total_tokens": report.after.total_tokens,
            "total_cost_usd": round(report.after.total_cost_usd, 6),
            "mean_latency_ms": round(report.after.mean_latency_ms, 2),
        },
        "summary": {
            "threshold": report.threshold,
            "improved": len(report.improved),
            "regressed": len(report.regressed),
            "flaky": len(report.flaky),
            "unchanged": len(report.unchanged),
            "added": len(report.added),
            "removed": len(report.removed),
            "mean_score_delta": round(report.mean_score_delta, 2),
            "pass_rate_delta": round(report.pass_rate_delta, 4),
            "token_delta": report.token_delta,
            "token_delta_pct": round(report.token_delta_pct, 2) if report.token_delta_pct is not None else None,
            "cost_delta_usd": round(report.cost_delta, 6),
            "latency_delta_ms": round(report.latency_delta, 2),
            "silent_regression": report.silent_regression,
        },
        "prompt_diff": (
            {
                "before_label": report.prompt_diff.before_label,
                "after_label": report.prompt_diff.after_label,
                "lines_added": report.prompt_diff.lines_added,
                "lines_removed": report.prompt_diff.lines_removed,
                "est_tokens_before": report.prompt_diff.est_tokens_before,
                "est_tokens_after": report.prompt_diff.est_tokens_after,
                "est_token_delta": report.prompt_diff.est_token_delta,
                "unified_diff": report.prompt_diff.unified_diff,
            }
            if report.prompt_diff
            else None
        ),
        "categories": [
            {
                "category": c.category,
                "total": c.total,
                "improved": c.improved,
                "regressed": c.regressed,
                "flaky": c.flaky,
                "unchanged": c.unchanged,
                "mean_score_before": c.mean_score_before,
                "mean_score_after": c.mean_score_after,
                "mean_score_delta": round(c.mean_score_delta, 2),
            }
            for c in report.categories
        ],
        "metric_averages": {
            k: {"before": v[0], "after": v[1], "delta": v[2]}
            for k, v in report.metric_averages.items()
        },
        "cases": [
            {
                "id": dc.id,
                "status": dc.status,
                "category": dc.category,
                "title": dc.title,
                "reason": dc.reason,
                "before_pass": dc.before.passed if dc.before else None,
                "after_pass": dc.after.passed if dc.after else None,
                "before_score": dc.before.score if dc.before else None,
                "after_score": dc.after.score if dc.after else None,
                "score_delta": dc.score_delta,
                "token_delta": dc.token_delta,
                "cost_delta_usd": dc.cost_delta,
                "latency_delta_ms": dc.latency_delta,
                "before_trials": dc.before.trial_count if dc.before else 0,
                "after_trials": dc.after.trial_count if dc.after else 0,
                "before_pass_rate": round(dc.before.pass_rate, 3) if dc.before else None,
                "after_pass_rate": round(dc.after.pass_rate, 3) if dc.after else None,
                "metric_deltas": {
                    k: {"before": v[0], "after": v[1], "delta": v[2]}
                    for k, v in dc.metric_deltas.items()
                },
                "before_note": dc.before.note if dc.before else "",
                "after_note": dc.after.note if dc.after else "",
            }
            for dc in report.cases
        ],
    }
    if gate is not None:
        data["gate"] = {
            "passed": gate.passed,
            "violations": [
                {
                    "rule": v.rule,
                    "message": v.message,
                    "actual": v.actual,
                    "limit": v.limit,
                }
                for v in gate.violations
            ],
        }
    return data


def render_json(report: DiffReport, gate: GateResult | None = None) -> str:
    return json.dumps(report_to_dict(report, gate), indent=2, ensure_ascii=False)


def render_history_json(history: HistoryReport) -> str:
    return json.dumps(
        {
            "runs": [
                {
                    "label": p.label,
                    "case_count": p.case_count,
                    "pass_count": p.pass_count,
                    "pass_rate": round(p.pass_rate, 4),
                    "mean_score": p.mean_score,
                    "total_tokens": p.total_tokens,
                    "total_cost_usd": p.total_cost_usd,
                }
                for p in history.points
            ],
            "brittle_cases": [
                {
                    "id": b.id,
                    "flips": b.flips,
                    "runs_seen": b.runs_seen,
                    "pass_count": b.pass_count,
                    "min_score": b.min_score,
                    "max_score": b.max_score,
                    "latest_passed": b.latest_passed,
                }
                for b in history.brittle_cases
            ],
        },
        indent=2,
        ensure_ascii=False,
    )
