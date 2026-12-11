"""Clean ANSI terminal renderer for diffs, gates, and history timelines."""

from __future__ import annotations

import os
import sys

from .history import HistoryReport
from .models import DiffCase, DiffReport, GateResult


class _Ansi:
    def __init__(self, enabled: bool) -> None:
        self.on = enabled

    def _w(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.on else text

    def bold(self, s: str) -> str:
        return self._w("1", s)

    def dim(self, s: str) -> str:
        return self._w("2", s)

    def green(self, s: str) -> str:
        return self._w("32", s)

    def red(self, s: str) -> str:
        return self._w("31", s)

    def yellow(self, s: str) -> str:
        return self._w("33", s)

    def cyan(self, s: str) -> str:
        return self._w("36", s)


def _use_color(no_color: bool) -> bool:
    if no_color or os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty()


def _signed(val: float, digits: int = 1) -> str:
    return f"{val:+.{digits}f}"


def _sparkline(values: list[float]) -> str:
    blocks = "▁▂▃▄▅▆▇█"
    if not values:
        return ""
    lo, hi = min(values), max(values)
    span = hi - lo or 1.0
    return "".join(blocks[min(len(blocks) - 1, int((v - lo) / span * (len(blocks) - 1)))] for v in values)


def render_terminal(
    report: DiffReport,
    *,
    gate: GateResult | None = None,
    show_all: bool = False,
    show_prompt_diff: bool = False,
    no_color: bool = False,
) -> str:
    c = _Ansi(_use_color(no_color))
    lines: list[str] = []

    # Header
    header = f"{report.before.label} -> {report.after.label}"
    lines.append(c.bold(header))

    # Counts summary line
    parts = [
        c.green(f"{len(report.improved)} improved"),
        c.red(f"{len(report.regressed)} regressed") if report.regressed else c.dim("0 regressed"),
    ]
    if report.flaky:
        parts.append(c.yellow(f"{len(report.flaky)} flaky"))
    parts.append(c.dim(f"{len(report.unchanged)} unchanged"))
    if report.added:
        parts.append(c.cyan(f"+{len(report.added)} added"))
    if report.removed:
        parts.append(c.yellow(f"-{len(report.removed)} removed"))
    lines.append("  " + " / ".join(parts))

    # Aggregate metrics line
    score_d = _signed(report.mean_score_delta, 1)
    score_col = c.green(score_d) if report.mean_score_delta > 0 else (c.red(score_d) if report.mean_score_delta < 0 else c.dim(score_d))
    pass_line = (
        f"  pass    {report.before.pass_count}/{report.before.case_count} ({report.before.pass_rate:.0%})"
        f" -> {report.after.pass_count}/{report.after.case_count} ({report.after.pass_rate:.0%})"
    )
    score_line = f"  score   {report.before.mean_score:.1f} -> {report.after.mean_score:.1f} ({score_col})"
    lines.append(pass_line)
    lines.append(score_line)

    if report.before.total_tokens or report.after.total_tokens:
        pct = f" ({report.token_delta_pct:+.1f}%)" if report.token_delta_pct is not None else ""
        lines.append(f"  tokens  {report.before.total_tokens} -> {report.after.total_tokens}{pct}")
    if report.before.total_cost_usd or report.after.total_cost_usd:
        pct = f" ({report.cost_delta_pct:+.1f}%)" if report.cost_delta_pct is not None else ""
        lines.append(f"  cost    ${report.before.total_cost_usd:.4f} -> ${report.after.total_cost_usd:.4f}{pct}")
    if report.before.mean_latency_ms or report.after.mean_latency_ms:
        pct = f" ({report.latency_delta_pct:+.1f}%)" if report.latency_delta_pct is not None else ""
        lines.append(f"  latency {report.before.mean_latency_ms:.0f}ms -> {report.after.mean_latency_ms:.0f}ms{pct}")

    if report.prompt_diff:
        pd = report.prompt_diff
        tok_d = f"{pd.est_token_delta:+d}" if pd.est_token_delta else "0"
        lines.append(
            f"  prompt  +{pd.lines_added}/-{pd.lines_removed} lines "
            f"(~{pd.est_tokens_before} -> ~{pd.est_tokens_after} est. tokens, {tok_d})"
        )

    # Silent regression warning — one of the signature signals of prompt-regress
    if report.silent_regression:
        lines.append("")
        lines.append(
            c.yellow(
                f"  ! Silent regression: mean score rose {report.mean_score_delta:+.1f}, "
                f"but {len(report.regressed)} case(s) regressed."
            )
        )

    # Prompt diff block if requested
    if show_prompt_diff and report.prompt_diff and report.prompt_diff.unified_diff:
        lines.append("")
        lines.append(c.bold("Prompt diff"))
        for ln in report.prompt_diff.unified_diff.splitlines():
            if ln.startswith("+") and not ln.startswith("+++"):
                lines.append("  " + c.green(ln))
            elif ln.startswith("-") and not ln.startswith("---"):
                lines.append("  " + c.red(ln))
            elif ln.startswith("@@"):
                lines.append("  " + c.cyan(ln))
            else:
                lines.append("  " + c.dim(ln))

    # Sub-metrics summary (when > 1 metric, e.g. ds-eval runs)
    if len(report.metric_averages) > 1:
        lines.append("")
        lines.append(c.bold("Metrics"))
        for k, (b_avg, a_avg, d) in report.metric_averages.items():
            ds = _signed(d, 1)
            ds_c = c.green(ds) if d > 0 else (c.red(ds) if d < 0 else c.dim(ds))
            lines.append(f"  {k:<16} {b_avg:>5.1f} -> {a_avg:<5.1f} ({ds_c})")

    # Category rollup when multiple categories exist
    if len(report.categories) > 1 and any(cat.total > 1 for cat in report.categories):
        lines.append("")
        lines.append(c.bold("Categories"))
        for cat in report.categories:
            sd = _signed(cat.mean_score_delta, 1)
            sd_c = c.green(sd) if cat.mean_score_delta > 0 else (c.red(sd) if cat.mean_score_delta < 0 else c.dim(sd))
            lines.append(
                f"  {cat.category:<16} {cat.mean_score_before:>5.1f} -> {cat.mean_score_after:<5.1f} ({sd_c})  "
                f"+{cat.improved} / -{cat.regressed}" + (f" / ~{cat.flaky}" if cat.flaky else "")
            )

    def _fmt_case(dc: DiffCase) -> str:
        b_sc = f"{dc.before.score:>5.1f}" if dc.before else "    -"
        a_sc = f"{dc.after.score:<5.1f}" if dc.after else "-    "
        d_str = _signed(dc.score_delta, 1) if (dc.before and dc.after) else ""
        if dc.status == "regressed":
            tag = c.red("REGRESS")
            d_col = c.red(f"{d_str:>6}")
        elif dc.status == "improved":
            tag = c.green("IMPROVE")
            d_col = c.green(f"{d_str:>6}")
        elif dc.status == "flaky":
            tag = c.yellow("FLAKY  ")
            d_col = c.yellow(f"{d_str:>6}")
        elif dc.status == "added":
            tag = c.cyan("ADDED  ")
            d_col = "      "
        elif dc.status == "removed":
            tag = c.yellow("REMOVED")
            d_col = "      "
        else:
            tag = c.dim("SAME   ")
            d_col = c.dim(f"{d_str:>6}")

        flip = ""
        if dc.before and dc.after and dc.before.passed != dc.after.passed:
            flip = " [pass->fail]" if not dc.after.passed else " [fail->pass]"
        elif dc.after and dc.after.trial_count > 1:
            flip = f" [{dc.after.pass_rate:.0%} of {dc.after.trial_count}]"

        note = (dc.after.note if dc.after and dc.after.note else "") or (dc.before.note if dc.before else "")
        return f"  {tag}  {dc.id:<18} {b_sc} -> {a_sc} {d_col}{flip}  {c.dim(note)}"

    sections: list[tuple[str, list[DiffCase]]] = [
        ("Regressed", report.regressed),
        ("Flaky", report.flaky),
        ("Improved", report.improved),
        ("Added", report.added),
        ("Removed", report.removed),
    ]
    if show_all:
        sections.append(("Unchanged", report.unchanged))

    for title, items in sections:
        if not items:
            continue
        lines.append("")
        lines.append(c.bold(f"{title} ({len(items)})"))
        for dc in items:
            lines.append(_fmt_case(dc))

    # Gate verdict
    if gate is not None:
        lines.append("")
        if gate.passed:
            lines.append(c.green(c.bold("GATE PASSED")) + c.dim(f" (max_regressions={gate.policy.max_regressions})"))
        else:
            lines.append(c.red(c.bold("GATE FAILED")))
            for v in gate.violations:
                lines.append("  " + c.red("x ") + v.message)

    return "\n".join(lines)


def render_history_terminal(history: HistoryReport, *, no_color: bool = False) -> str:
    c = _Ansi(_use_color(no_color))
    lines: list[str] = []
    if not history.points:
        return "No runs found."

    scores = [p.mean_score for p in history.points]
    lines.append(c.bold(f"Run History ({len(history.points)} runs)") + f"  {_sparkline(scores)}")
    lines.append("")
    lines.append(c.dim(f"  {'Run':<18} {'Pass':>12} {'Score':>7} {'Tokens':>9}"))
    for p in history.points:
        rate = f"{p.pass_count}/{p.case_count} ({p.pass_rate:.0%})"
        lines.append(f"  {p.label:<18} {rate:>12} {p.mean_score:>7.1f} {p.total_tokens:>9}")

    if history.brittle_cases:
        lines.append("")
        lines.append(c.bold(f"Volatile / Brittle Cases ({len(history.brittle_cases)})"))
        for b in history.brittle_cases[:12]:
            state = c.green("pass") if b.latest_passed else c.red("fail")
            lines.append(
                f"  {b.id:<18} flips={b.flips}  pass={b.pass_count}/{b.runs_seen}  "
                f"score={b.min_score:.0f}..{b.max_score:.0f}  latest={state}"
            )
    return "\n".join(lines)
