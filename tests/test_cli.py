"""End-to-end CLI and renderer tests."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "prompt_regress.py"), *args],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )


def test_cli_diff_terminal_and_json():
    proc = _run("diff", "prompts/v12.md", "prompts/v13.md", "--no-color", "--prompt-diff")
    assert proc.returncode == 0
    assert "6 improved" in proc.stdout
    assert "2 regressed" in proc.stdout
    assert "Silent regression" in proc.stdout
    assert "Prompt diff" in proc.stdout

    jproc = _run("diff", "prompts/v12.md", "prompts/v13.md", "--format", "json")
    assert jproc.returncode == 0
    data = json.loads(jproc.stdout)
    assert data["summary"]["silent_regression"] is True
    assert data["summary"]["regressed"] == 2
    assert data["summary"]["improved"] == 6


def test_cli_gate_exit_codes_and_markdown_html(tmp_path: Path):
    fail = _run("gate", "prompts/v12.md", "prompts/v13.md", "--max-regressions", "0", "--format", "github-md")
    assert fail.returncode == 1
    assert "## prompt-regress: FAIL" in fail.stdout
    assert "### Regressed (2)" in fail.stdout

    html_out = tmp_path / "report.html"
    ok = _run(
        "gate",
        "prompts/v12.md",
        "prompts/v13.md",
        "--max-regressions",
        "2",
        "--format",
        "html",
        "--out",
        str(html_out),
    )
    assert ok.returncode == 0
    body = html_out.read_text(encoding="utf-8")
    assert "<!DOCTYPE html>" in body
    assert "Silent regression detected" in body
    assert "delete-007" in body


def test_cli_history_and_inspect():
    h = _run("history", "runs", "--no-color")
    assert h.returncode == 0
    assert "v12" in h.stdout and "v13" in h.stdout
    assert "Volatile / Brittle Cases" in h.stdout

    ins = _run("inspect", "prompts/v12.md")
    assert ins.returncode == 0
    assert "cases:      16" in ins.stdout


def test_cli_run_wrapper_records_multi_trial_artifact(tmp_path: Path):
    out = tmp_path / "recorded.json"
    cmd = (
        f'{sys.executable} -c "import json, sys; '
        "json.dump([{'id':'btn-1','pass':True,'score':90,'tokens':300}], open(sys.argv[1],'w'))\" {out}"
    )
    proc = _run("run", "--prompt", "prompts/v13.md", "--cmd", cmd, "--out", str(out), "--trials", "2")
    assert proc.returncode == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["trials"] == 2
    assert len(saved["cases"]) == 2
