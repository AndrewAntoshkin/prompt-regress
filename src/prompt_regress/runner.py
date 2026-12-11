"""Wrap any external eval command to record a reproducible run artifact."""

from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from .loaders import load_run


def run_eval_command(
    *,
    cmd_template: str,
    prompt_path: Path,
    out_path: Path,
    label: str | None = None,
    trials: int = 1,
) -> Path:
    """Execute an external eval harness 1..N times and save a normalized artifact.

    Supported placeholders in `cmd_template`:
      {prompt} -> path to prompt file
      {out}    -> path where the command should write its raw output JSON/JSONL
      {trial}  -> 1-based trial index
    """
    if not prompt_path.exists():
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prompt_text = prompt_path.read_text(encoding="utf-8", errors="replace")

    all_cases: list[dict] = []
    started = time.monotonic()

    for trial_idx in range(1, max(1, trials) + 1):
        trial_out = (
            out_path
            if trials == 1
            else out_path.parent / f".{out_path.stem}.trial{trial_idx}{out_path.suffix or '.json'}"
        )
        cmd = (
            cmd_template.replace("{prompt}", str(prompt_path))
            .replace("{out}", str(trial_out))
            .replace("{trial}", str(trial_idx))
        )
        proc = subprocess.run(cmd, shell=True, capture_output=True, text=True)
        if proc.returncode != 0:
            raise RuntimeError(
                f"Eval command failed (exit {proc.returncode}) on trial {trial_idx}:\n"
                f"  cmd: {cmd}\n"
                f"  stderr: {proc.stderr.strip()}"
            )

        if trial_out.exists():
            art = load_run(trial_out, prompt_file=prompt_path, label=label or prompt_path.stem)
        elif proc.stdout.strip():
            trial_out.write_text(proc.stdout, encoding="utf-8")
            art = load_run(trial_out, prompt_file=prompt_path, label=label or prompt_path.stem)
        else:
            raise RuntimeError(f"Command succeeded but produced neither {trial_out} nor stdout JSON.")

        for case in art.cases.values():
            all_cases.append(
                {
                    "id": case.id,
                    "pass": case.passed,
                    "score": case.score,
                    "tokens": case.tokens,
                    "cost_usd": case.cost_usd,
                    "latency_ms": case.latency_ms,
                    "category": case.category,
                    "title": case.title,
                    "note": case.note,
                    "metrics": case.metrics,
                    "screenshot": case.screenshot,
                }
            )
        if trials > 1 and trial_out.exists():
            trial_out.unlink()

    duration_ms = round((time.monotonic() - started) * 1000, 1)
    payload = {
        "label": label or prompt_path.stem,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "prompt_path": str(prompt_path),
        "prompt": prompt_text,
        "trials": trials,
        "command": cmd_template,
        "duration_ms": duration_ms,
        "cases": all_cases,
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path
