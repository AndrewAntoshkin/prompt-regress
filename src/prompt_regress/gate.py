"""CI regression gate evaluator."""

from __future__ import annotations

from .models import DiffReport, GatePolicy, GateResult, GateViolation


def evaluate_gate(report: DiffReport, policy: GatePolicy) -> GateResult:
    """Evaluate a DiffReport against CI budget rules."""
    violations: list[GateViolation] = []

    reg_count = len(report.regressed)
    if reg_count > policy.max_regressions:
        ids = ", ".join(c.id for c in report.regressed[:5])
        suffix = f" (+{reg_count - 5} more)" if reg_count > 5 else ""
        violations.append(
            GateViolation(
                rule="max_regressions",
                message=f"{reg_count} regressed case(s) exceed limit {policy.max_regressions}: {ids}{suffix}",
                actual=str(reg_count),
                limit=str(policy.max_regressions),
            )
        )

    if policy.max_pass_flips is not None:
        flips = [c for c in report.regressed if c.before and c.after and c.before.passed and not c.after.passed]
        if len(flips) > policy.max_pass_flips:
            violations.append(
                GateViolation(
                    rule="max_pass_flips",
                    message=f"{len(flips)} pass->fail flip(s) exceed limit {policy.max_pass_flips}",
                    actual=str(len(flips)),
                    limit=str(policy.max_pass_flips),
                )
            )

    if policy.max_score_drop is not None:
        drop = -report.mean_score_delta
        if drop > policy.max_score_drop:
            violations.append(
                GateViolation(
                    rule="max_score_drop",
                    message=f"Mean score dropped by {drop:.1f} pts (max allowed: {policy.max_score_drop:g})",
                    actual=f"-{drop:.1f}",
                    limit=f"-{policy.max_score_drop:g}",
                )
            )

    if policy.min_mean_score is not None and report.after.mean_score < policy.min_mean_score:
        violations.append(
            GateViolation(
                rule="min_mean_score",
                message=f"Mean score {report.after.mean_score:.1f} is below minimum {policy.min_mean_score:g}",
                actual=f"{report.after.mean_score:.1f}",
                limit=f">={policy.min_mean_score:g}",
            )
        )

    if policy.min_pass_rate is not None:
        pct = report.after.pass_rate * 100.0
        if pct < policy.min_pass_rate:
            violations.append(
                GateViolation(
                    rule="min_pass_rate",
                    message=f"Pass rate {pct:.1f}% is below minimum {policy.min_pass_rate:g}%",
                    actual=f"{pct:.1f}%",
                    limit=f">={policy.min_pass_rate:g}%",
                )
            )

    if policy.max_token_increase_pct is not None and report.token_delta_pct is not None:
        if report.token_delta_pct > policy.max_token_increase_pct:
            violations.append(
                GateViolation(
                    rule="max_token_increase_pct",
                    message=f"Token usage increased +{report.token_delta_pct:.1f}% (max +{policy.max_token_increase_pct:g}%)",
                    actual=f"+{report.token_delta_pct:.1f}%",
                    limit=f"+{policy.max_token_increase_pct:g}%",
                )
            )

    if policy.max_cost_increase_pct is not None and report.cost_delta_pct is not None:
        if report.cost_delta_pct > policy.max_cost_increase_pct:
            violations.append(
                GateViolation(
                    rule="max_cost_increase_pct",
                    message=f"Cost increased +{report.cost_delta_pct:.1f}% (max +{policy.max_cost_increase_pct:g}%)",
                    actual=f"+{report.cost_delta_pct:.1f}%",
                    limit=f"+{policy.max_cost_increase_pct:g}%",
                )
            )

    if policy.max_latency_increase_pct is not None and report.latency_delta_pct is not None:
        if report.latency_delta_pct > policy.max_latency_increase_pct:
            violations.append(
                GateViolation(
                    rule="max_latency_increase_pct",
                    message=f"Mean latency increased +{report.latency_delta_pct:.1f}% (max +{policy.max_latency_increase_pct:g}%)",
                    actual=f"+{report.latency_delta_pct:.1f}%",
                    limit=f"+{policy.max_latency_increase_pct:g}%",
                )
            )

    if policy.max_flaky is not None and len(report.flaky) > policy.max_flaky:
        violations.append(
            GateViolation(
                rule="max_flaky",
                message=f"{len(report.flaky)} flaky case(s) exceed limit {policy.max_flaky}",
                actual=str(len(report.flaky)),
                limit=str(policy.max_flaky),
            )
        )

    return GateResult(passed=len(violations) == 0, policy=policy, violations=violations)
