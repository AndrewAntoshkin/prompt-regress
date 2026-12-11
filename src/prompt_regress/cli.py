"""Command-line interface for prompt-regress."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .compare import compare_runs
from .gate import evaluate_gate
from .history import load_history
from .loaders import load_run
from .models import GatePolicy
from .render_html import render_html
from .render_json import render_history_json, render_json
from .render_markdown import render_markdown
from .render_terminal import render_history_terminal, render_terminal
from .runner import run_eval_command


def _add_common_diff_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("before", help="Baseline run file, ds-eval dir, or prompt file (e.g. prompts/v12.md)")
    p.add_argument("after", help="Candidate run file, ds-eval dir, or prompt file (e.g. prompts/v13.md)")
    p.add_argument("--before-prompt", dest="before_prompt", help="Explicit baseline prompt file for prompt diff")
    p.add_argument("--after-prompt", dest="after_prompt", help="Explicit candidate prompt file for prompt diff")
    p.add_argument("--before-label", dest="before_label", help="Display label for baseline run")
    p.add_argument("--after-label", dest="after_label", help="Display label for candidate run")
    p.add_argument("--threshold", type=float, default=10.0, help="Score delta threshold for improved/regressed (default: 10)")
    p.add_argument("--category", help="Only compare cases in this category")
    p.add_argument("--strict-ids", action="store_true", help="Error if case IDs differ between baseline and candidate")
    p.add_argument(
        "--format",
        choices=["terminal", "markdown", "github-md", "json", "html"],
        default="terminal",
        help="Output format (default: terminal)",
    )
    p.add_argument("--out", type=Path, help="Write report to a file instead of stdout")
    p.add_argument("--all", dest="show_all", action="store_true", help="Include unchanged cases in terminal output")
    p.add_argument("--prompt-diff", dest="show_prompt_diff", action="store_true", help="Show unified prompt diff in terminal output")
    p.add_argument("--no-color", action="store_true", help="Disable ANSI colors")


def _add_gate_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--max-regressions", type=int, default=0, help="Maximum allowed regressed cases (default: 0)")
    p.add_argument("--max-pass-flips", type=int, default=None, help="Maximum allowed pass->fail flips")
    p.add_argument("--max-score-drop", type=float, default=None, help="Maximum allowed mean score drop (points)")
    p.add_argument("--min-mean-score", type=float, default=None, help="Minimum required candidate mean score")
    p.add_argument("--min-pass-rate", type=float, default=None, help="Minimum required candidate pass rate (0-100%%)")
    p.add_argument("--max-token-increase", type=float, default=None, help="Maximum allowed token increase (%%)")
    p.add_argument("--max-cost-increase", type=float, default=None, help="Maximum allowed cost increase (%%)")
    p.add_argument("--max-latency-increase", type=float, default=None, help="Maximum allowed latency increase (%%)")
    p.add_argument("--max-flaky", type=int, default=None, help="Maximum allowed flaky cases")


def _emit(text: str, out: Path | None) -> None:
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
    else:
        print(text)


def _cmd_diff_or_gate(args: argparse.Namespace, is_gate: bool) -> int:
    before = load_run(args.before, prompt_file=args.before_prompt, label=args.before_label)
    after = load_run(args.after, prompt_file=args.after_prompt, label=args.after_label)
    report = compare_runs(
        before,
        after,
        threshold=args.threshold,
        strict_ids=args.strict_ids,
        category_filter=args.category,
    )

    gate_result = None
    if is_gate:
        policy = GatePolicy(
            max_regressions=args.max_regressions,
            max_pass_flips=args.max_pass_flips,
            max_score_drop=args.max_score_drop,
            min_mean_score=args.min_mean_score,
            min_pass_rate=args.min_pass_rate,
            max_token_increase_pct=args.max_token_increase,
            max_cost_increase_pct=args.max_cost_increase,
            max_latency_increase_pct=args.max_latency_increase,
            max_flaky=args.max_flaky,
        )
        gate_result = evaluate_gate(report, policy)

    fmt = args.format
    if fmt == "json":
        text = render_json(report, gate=gate_result)
    elif fmt in ("markdown", "github-md"):
        text = render_markdown(report, gate=gate_result)
    elif fmt == "html":
        text = render_html(report, gate=gate_result)
    else:
        text = render_terminal(
            report,
            gate=gate_result,
            show_all=args.show_all,
            show_prompt_diff=args.show_prompt_diff,
            no_color=args.no_color,
        )

    _emit(text, args.out)
    if gate_result is not None and not gate_result.passed:
        return 1
    return 0


def _cmd_history(args: argparse.Namespace) -> int:
    history = load_history([Path(p) for p in args.paths])
    if args.format == "json":
        _emit(render_history_json(history), args.out)
    else:
        _emit(render_history_terminal(history, no_color=args.no_color), args.out)
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    out = run_eval_command(
        cmd_template=args.cmd,
        prompt_path=Path(args.prompt),
        out_path=Path(args.out),
        label=args.label,
        trials=args.trials,
    )
    art = load_run(out)
    print(
        f"Saved {art.label} ({art.case_count} cases, {art.pass_count}/{art.case_count} pass, "
        f"mean {art.mean_score:.1f}) -> {out}"
    )
    return 0


def _cmd_inspect(args: argparse.Namespace) -> int:
    art = load_run(args.target, prompt_file=args.prompt)
    print(f"label:      {art.label}")
    print(f"format:     {art.source_format}")
    if art.model:
        print(f"model:      {art.model}")
    print(f"cases:      {art.case_count}")
    print(f"pass rate:  {art.pass_count}/{art.case_count} ({art.pass_rate:.0%})")
    print(f"mean score: {art.mean_score:.1f}")
    if art.total_tokens:
        print(f"tokens:     {art.total_tokens}")
    if art.total_cost_usd:
        print(f"cost:       ${art.total_cost_usd:.4f}")
    if art.mean_latency_ms:
        print(f"latency:    {art.mean_latency_ms:.0f}ms")
    cats = sorted({c.category for c in art.cases.values()})
    print(f"categories: {', '.join(cats)}")
    flaky = [c.id for c in art.cases.values() if c.is_flaky]
    if flaky:
        print(f"flaky:      {', '.join(flaky)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="prompt-regress",
        description="Catch silent prompt & eval regressions across ds-eval, Promptfoo, JSONL, and custom LLM suites.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_diff = sub.add_parser("diff", help="Compare a baseline run against a candidate run")
    _add_common_diff_args(p_diff)

    p_gate = sub.add_parser("gate", help="Diff two runs and exit non-zero if CI regression budgets are breached")
    _add_common_diff_args(p_gate)
    _add_gate_args(p_gate)

    p_hist = sub.add_parser("history", help="Show pass-rate trend and chronically brittle cases across multiple runs")
    p_hist.add_argument("paths", nargs="+", help="Run files or directory of runs")
    p_hist.add_argument("--format", choices=["terminal", "json"], default="terminal")
    p_hist.add_argument("--out", type=Path)
    p_hist.add_argument("--no-color", action="store_true")

    p_run = sub.add_parser("run", help="Execute any external eval command 1..N times and save a normalized artifact")
    p_run.add_argument("--prompt", required=True, help="Path to prompt / rules file")
    p_run.add_argument("--cmd", required=True, help="Shell command template using {prompt}, {out}, {trial}")
    p_run.add_argument("--out", required=True, help="Output JSON artifact path")
    p_run.add_argument("--label", help="Run label (defaults to prompt filename stem)")
    p_run.add_argument("--trials", type=int, default=1, help="Number of repeated trials per case (default: 1)")

    p_ins = sub.add_parser("inspect", help="Inspect a single run artifact and show detected format & summary")
    p_ins.add_argument("target", help="Run file, ds-eval dir, or prompt file")
    p_ins.add_argument("--prompt", help="Optional prompt file")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "diff":
            return _cmd_diff_or_gate(args, is_gate=False)
        if args.command == "gate":
            return _cmd_diff_or_gate(args, is_gate=True)
        if args.command == "history":
            return _cmd_history(args)
        if args.command == "run":
            return _cmd_run(args)
        if args.command == "inspect":
            return _cmd_inspect(args)
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
