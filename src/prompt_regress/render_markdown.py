"""GitHub PR comment & Markdown renderer."""

from __future__ import annotations

from .models import DiffCase, DiffReport, GateResult


def _esc_md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip()


def _case_row(dc: DiffCase) -> str:
    b_p = "pass" if (dc.before and dc.before.passed) else ("fail" if dc.before else "-")
    a_p = "pass" if (dc.after and dc.after.passed) else ("fail" if dc.after else "-")
    b_s = f"{dc.before.score:.1f}" if dc.before else "-"
    a_s = f"{dc.after.score:.1f}" if dc.after else "-"
    delta = f"{dc.score_delta:+.1f}" if (dc.before and dc.after) else "-"
    note = _esc_md((dc.after.note if dc.after and dc.after.note else "") or (dc.before.note if dc.before else ""))
    return f"| `{dc.id}` | {b_p} -> {a_p} | {b_s} -> {a_s} ({delta}) | {note} |"


def render_markdown(report: DiffReport, *, gate: GateResult | None = None) -> str:
    lines: list[str] = []

    if gate is not None:
        badge = "PASS" if gate.passed else "FAIL"
        lines.append(f"## prompt-regress: {badge} (`{report.before.label}` -> `{report.after.label}`)")
    else:
        lines.append(f"## prompt-regress: `{report.before.label}` -> `{report.after.label}`")

    lines.append("")
    lines.append("| Metric | Before | After | Delta |")
    lines.append("|---|---:|---:|---:|")
    lines.append(
        f"| Pass rate | {report.before.pass_count}/{report.before.case_count} ({report.before.pass_rate:.0%}) "
        f"| {report.after.pass_count}/{report.after.case_count} ({report.after.pass_rate:.0%}) "
        f"| {report.pass_rate_delta * 100:+.1f} pp |"
    )
    lines.append(
        f"| Mean score | {report.before.mean_score:.1f} | {report.after.mean_score:.1f} | {report.mean_score_delta:+.1f} |"
    )
    if report.before.total_tokens or report.after.total_tokens:
        pct = f" ({report.token_delta_pct:+.1f}%)" if report.token_delta_pct is not None else ""
        lines.append(
            f"| Tokens | {report.before.total_tokens:,} | {report.after.total_tokens:,} | {report.token_delta:+,}{pct} |"
        )
    if report.before.total_cost_usd or report.after.total_cost_usd:
        pct = f" ({report.cost_delta_pct:+.1f}%)" if report.cost_delta_pct is not None else ""
        lines.append(
            f"| Cost | ${report.before.total_cost_usd:.4f} | ${report.after.total_cost_usd:.4f} | ${report.cost_delta:+.4f}{pct} |"
        )
    if report.before.mean_latency_ms or report.after.mean_latency_ms:
        pct = f" ({report.latency_delta_pct:+.1f}%)" if report.latency_delta_pct is not None else ""
        lines.append(
            f"| Mean latency | {report.before.mean_latency_ms:.0f} ms | {report.after.mean_latency_ms:.0f} ms | {report.latency_delta:+.0f} ms{pct} |"
        )

    lines.append("")
    lines.append(
        f"**Cases:** {len(report.improved)} improved · {len(report.regressed)} regressed · "
        f"{len(report.flaky)} flaky · {len(report.unchanged)} unchanged"
    )

    if report.silent_regression:
        lines.append("")
        lines.append(
            f"> **Warning (Silent Regression):** Mean score rose `{report.mean_score_delta:+.1f}`, "
            f"but **{len(report.regressed)}** case(s) regressed."
        )

    if gate is not None and not gate.passed:
        lines.append("")
        lines.append("### Gate Violations")
        for v in gate.violations:
            lines.append(f"- **{v.rule}:** {v.message}")

    if report.regressed:
        lines.append("")
        lines.append(f"### Regressed ({len(report.regressed)})")
        lines.append("")
        lines.append("| Case | Pass | Score | Note |")
        lines.append("|---|---|---:|---|")
        for dc in report.regressed:
            lines.append(_case_row(dc))

    if report.flaky:
        lines.append("")
        lines.append(f"### Flaky ({len(report.flaky)})")
        lines.append("")
        lines.append("| Case | Pass | Score | Note |")
        lines.append("|---|---|---:|---|")
        for dc in report.flaky:
            lines.append(_case_row(dc))

    if report.improved:
        lines.append("")
        lines.append(f"<details><summary>Improved ({len(report.improved)})</summary>")
        lines.append("")
        lines.append("| Case | Pass | Score | Note |")
        lines.append("|---|---|---:|---|")
        for dc in report.improved:
            lines.append(_case_row(dc))
        lines.append("")
        lines.append("</details>")

    if report.prompt_diff and report.prompt_diff.unified_diff:
        pd = report.prompt_diff
        lines.append("")
        lines.append(
            f"<details><summary>Prompt diff (+{pd.lines_added}/-{pd.lines_removed} lines, "
            f"~{pd.est_tokens_before} -> ~{pd.est_tokens_after} tokens)</summary>"
        )
        lines.append("")
        lines.append("```diff")
        lines.append(pd.unified_diff.rstrip())
        lines.append("```")
        lines.append("")
        lines.append("</details>")

    return "\n".join(lines) + "\n"
