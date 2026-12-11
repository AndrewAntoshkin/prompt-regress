"""Prompt file diffing, token estimation, and git ref reading."""

from __future__ import annotations

import difflib
import math
import subprocess
from pathlib import Path

from .models import PromptDiff


def estimate_tokens(text: str) -> int:
    """Fast model-agnostic token estimate (~4 chars/token with word floor)."""
    if not text or not text.strip():
        return 0
    char_est = math.ceil(len(text) / 4)
    word_est = math.ceil(len(text.split()) * 1.3)
    return max(1, round((char_est + word_est) / 2))


def diff_prompts(
    before_text: str,
    after_text: str,
    before_label: str = "before",
    after_label: str = "after",
) -> PromptDiff:
    before_lines = before_text.splitlines(keepends=True)
    after_lines = after_text.splitlines(keepends=True)
    unified = list(
        difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile=before_label,
            tofile=after_label,
            n=2,
        )
    )
    added = sum(1 for ln in unified if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in unified if ln.startswith("-") and not ln.startswith("---"))
    return PromptDiff(
        before_label=before_label,
        after_label=after_label,
        before_text=before_text,
        after_text=after_text,
        unified_diff="".join(unified),
        lines_added=added,
        lines_removed=removed,
        est_tokens_before=estimate_tokens(before_text),
        est_tokens_after=estimate_tokens(after_text),
    )


def read_git_file(ref: str, rel_path: str, cwd: Path | None = None) -> str | None:
    """Read a prompt or run file from a git revision (`git show <ref>:<path>`)."""
    proc = subprocess.run(
        ["git", "show", f"{ref}:{rel_path}"],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout
