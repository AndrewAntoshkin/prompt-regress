"""Core regression comparison, flakiness detection, and category rollups."""

from __future__ import annotations

import math

from .models import (
    CaseResult,
    CategorySummary,
    DiffCase,
    DiffReport,
    PromptDiff,
    RunArtifact,
)
from .prompt_diff import diff_prompts


def _wilson_overlap(p1: float, n1: int, p2: float, n2: int) -> bool:
    """Return True if two binomial pass rates are statistically indistinguishable (noisy/flaky)."""
    if n1 < 2 or n2 < 2:
        return False
    # Two-proportion z-test at alpha ~= 0.10 (z = 1.645)
    k1 = round(p1 * n1)
    k2 = round(p2 * n2)
    pooled = (k1 + k2) / (n1 + n2)
    if pooled in (0.0, 1.0):
        return True
    se = math.sqrt(pooled * (1.0 - pooled) * (1.0 / n1 + 1.0 / n2))
    if se == 0:
        return True
    z = abs(p2 - p1) / se
    return z < 1.645


def classify_case(
    before: CaseResult,
    after: CaseResult,
    threshold: float = 10.0,
) -> tuple[str, str]:
    """Classify a matched case as regressed, improved, flaky, or unchanged."""
    score_delta = round(after.score - before.score, 2)

    # Multi-trial statistical check when both sides have >= 2 trials
    if before.trial_count >= 2 and after.trial_count >= 2:
        rate_delta = after.pass_rate - before.pass_rate
        if (before.is_flaky or after.is_flaky) and abs(score_delta) < threshold:
            if _wilson_overlap(before.pass_rate, before.trial_count, after.pass_rate, after.trial_count):
                return (
                    "flaky",
                    f"pass rate {before.pass_rate:.0%} -> {after.pass_rate:.0%} "
                    f"across {before.trial_count}/{after.trial_count} trials (within noise)",
                )
        if rate_delta <= -0.25:
            return (
                "regressed",
                f"pass rate dropped {before.pass_rate:.0%} -> {after.pass_rate:.0%}",
            )
        if rate_delta >= 0.25:
            return (
                "improved",
                f"pass rate rose {before.pass_rate:.0%} -> {after.pass_rate:.0%}",
            )

    # Single-trial or decisive pass/fail flip
    if before.passed != after.passed:
        if after.passed:
            return "improved", "fail -> pass"
        return "regressed", "pass -> fail"

    # Multi-trial flakiness where neither side flipped majority but trials are unstable
    if after.is_flaky and not before.is_flaky and abs(score_delta) < threshold:
        return (
            "flaky",
            f"became unstable ({after.pass_rate:.0%} across {after.trial_count} trials)",
        )

    # Score movement beyond threshold
    if score_delta >= threshold:
        return "improved", f"score +{score_delta:.1f} (>= +{threshold:g})"
    if score_delta <= -threshold:
        return "regressed", f"score {score_delta:.1f} (<= -{threshold:g})"

    return "unchanged", "within threshold"


def _compute_metric_deltas(
    before: CaseResult,
    after: CaseResult,
) -> dict[str, tuple[float, float, float]]:
    keys = sorted(set(before.metrics) & set(after.metrics))
    return {
        k: (
            round(before.metrics[k], 2),
            round(after.metrics[k], 2),
            round(after.metrics[k] - before.metrics[k], 2),
        )
        for k in keys
    }


def compare_runs(
    before: RunArtifact,
    after: RunArtifact,
    *,
    threshold: float = 10.0,
    strict_ids: bool = False,
    category_filter: str | None = None,
) -> DiffReport:
    """Compare baseline and candidate eval runs into a full DiffReport."""
    all_ids = list(dict.fromkeys([*before.cases.keys(), *after.cases.keys()]))
    diff_cases: list[DiffCase] = []

    for cid in all_ids:
        b = before.cases.get(cid)
        a = after.cases.get(cid)

        cat = (a.category if a else "") or (b.category if b else "") or "general"
        if category_filter and cat.lower() != category_filter.lower():
            continue

        if b is None or a is None:
            if strict_ids:
                raise ValueError(f"Case '{cid}' is missing from one run")
            if b is None and a is not None:
                diff_cases.append(
                    DiffCase(
                        id=cid,
                        status="added",
                        before=None,
                        after=a,
                        score_delta=a.score,
                        token_delta=a.tokens,
                        cost_delta=a.cost_usd,
                        latency_delta=a.latency_ms,
                        reason="new case in candidate",
                        category=cat,
                        title=a.title,
                    )
                )
            elif b is not None and a is None:
                diff_cases.append(
                    DiffCase(
                        id=cid,
                        status="removed",
                        before=b,
                        after=None,
                        score_delta=-b.score,
                        token_delta=-b.tokens,
                        cost_delta=-b.cost_usd,
                        latency_delta=-b.latency_ms,
                        reason="missing from candidate",
                        category=cat,
                        title=b.title,
                    )
                )
            continue

        status, reason = classify_case(b, a, threshold=threshold)
        diff_cases.append(
            DiffCase(
                id=cid,
                status=status,
                before=b,
                after=a,
                score_delta=round(a.score - b.score, 2),
                token_delta=a.tokens - b.tokens,
                cost_delta=round(a.cost_usd - b.cost_usd, 6),
                latency_delta=round(a.latency_ms - b.latency_ms, 2),
                metric_deltas=_compute_metric_deltas(b, a),
                reason=reason,
                category=cat,
                title=a.title or b.title,
            )
        )

    # Category summaries (over shared cases)
    cat_groups: dict[str, list[DiffCase]] = {}
    for dc in diff_cases:
        if dc.before is None or dc.after is None:
            continue
        cat_groups.setdefault(dc.category, []).append(dc)

    categories: list[CategorySummary] = []
    for cat_name in sorted(cat_groups):
        grp = cat_groups[cat_name]
        categories.append(
            CategorySummary(
                category=cat_name,
                total=len(grp),
                improved=sum(1 for x in grp if x.status == "improved"),
                regressed=sum(1 for x in grp if x.status == "regressed"),
                flaky=sum(1 for x in grp if x.status == "flaky"),
                unchanged=sum(1 for x in grp if x.status == "unchanged"),
                mean_score_before=round(sum(x.before.score for x in grp if x.before) / len(grp), 2),
                mean_score_after=round(sum(x.after.score for x in grp if x.after) / len(grp), 2),
            )
        )

    # Aggregate sub-metric averages across shared cases
    shared = [dc for dc in diff_cases if dc.before is not None and dc.after is not None]
    all_metric_keys = sorted({k for dc in shared for k in dc.metric_deltas})
    metric_averages: dict[str, tuple[float, float, float]] = {}
    for k in all_metric_keys:
        vals = [dc.metric_deltas[k] for dc in shared if k in dc.metric_deltas]
        if vals:
            avg_b = round(sum(v[0] for v in vals) / len(vals), 2)
            avg_a = round(sum(v[1] for v in vals) / len(vals), 2)
            metric_averages[k] = (avg_b, avg_a, round(avg_a - avg_b, 2))

    # Prompt diff if both runs carry prompt text
    p_diff: PromptDiff | None = None
    if before.prompt_text is not None and after.prompt_text is not None:
        p_diff = diff_prompts(
            before.prompt_text,
            after.prompt_text,
            before_label=before.prompt_path or before.label,
            after_label=after.prompt_path or after.label,
        )

    # Silent regression: aggregate mean score improved (or stayed flat) while individual cases regressed!
    regressed_count = sum(1 for dc in diff_cases if dc.status == "regressed")
    mean_delta = after.mean_score - before.mean_score
    silent = regressed_count > 0 and mean_delta >= 0

    return DiffReport(
        before=before,
        after=after,
        cases=diff_cases,
        threshold=threshold,
        prompt_diff=p_diff,
        categories=categories,
        metric_averages=metric_averages,
        silent_regression=silent,
    )
