#!/usr/bin/env python3
"""Backwards-compatible entry point so `python3 prompt_regress.py ...` works without installing."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"

# Avoid this top-level shim shadowing the `prompt_regress` package inside `src/`.
sys.path = [str(SRC)] + [p for p in sys.path if Path(p or ".").resolve() != ROOT]

from prompt_regress.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
