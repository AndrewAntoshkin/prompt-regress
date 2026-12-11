"""Universal auto-detecting loaders for eval runs and prompt snapshots.

Supported inputs:
  1. ds-eval run directory (with `report.json` or `<case>/result.json`)
  2. ds-eval `report.json`
  3. Promptfoo JSON (`results.results`)
  4. Generic JSON / JSONL (including multi-trial runs and `runs/v12.json` format)
  5. Prompt file shortcut (`prompts/v12.md` -> resolves sibling `runs/v12.{json,jsonl}` or `runs/v12/`)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import CaseResult, RunArtifact, TrialResult


def _to_float(val: Any, default: float = 0.0) -> float:
    if val is None or isinstance(val, bool):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _to_int(val: Any, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return default


def _infer_category(case_id: str, item: dict[str, Any]) -> str:
    for key in ("category", "suite", "group", "tag"):
        v = item.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    tags = item.get("tags")
    if isinstance(tags, list) and tags:
        return str(tags[0]).strip()
    # Infer from id prefix like "a11y-labels-001" or "select-001"
    m = re.match(r"^([a-zA-Z][a-zA-Z0-9_]*)[-_]\d+", case_id)
    if m:
        return m.group(1).lower()
    if "-" in case_id:
        return case_id.split("-", 1)[0].lower()
    return "general"


def _normalize_score(raw_score: float) -> float:
    """Normalize 0..1 fractional scores to 0..100 scale when clearly fractional."""
    if 0.0 < raw_score <= 1.0:
        return round(raw_score * 100.0, 2)
    return round(raw_score, 2)


def _extract_primary_score(item: dict[str, Any]) -> tuple[float, dict[str, float]]:
    metrics: dict[str, float] = {}
    scores_obj = item.get("scores")
    if isinstance(scores_obj, dict):
        for k, v in scores_obj.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                metrics[k] = round(float(v), 2)
    extra_metrics = item.get("metrics")
    if isinstance(extra_metrics, dict):
        for k, v in extra_metrics.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                metrics[k] = round(float(v), 2)

    # Check common top-level score keys
    for key in ("overall", "score", "ds", "ds_compliance", "points", "grade"):
        if key in item and isinstance(item[key], (int, float)) and not isinstance(item[key], bool):
            val = float(item[key])
            if key == "ds":
                metrics.setdefault("ds", round(val, 2))
            if key in ("score", "overall") and 0.0 <= val <= 1.0 and item.get("score_scale") != 100:
                # Only rescale 0..1 if passed/success boolean or fractional score exists
                if val in (0.0, 1.0) and ("ds" in item or isinstance(scores_obj, dict)):
                    pass
                else:
                    return _normalize_score(val), metrics
            return round(val, 2), metrics

    if isinstance(scores_obj, dict):
        for key in ("overall", "ds_compliance", "score", "total"):
            if key in scores_obj and isinstance(scores_obj[key], (int, float)):
                return round(float(scores_obj[key]), 2), metrics
        if metrics:
            return round(sum(metrics.values()) / len(metrics), 2), metrics

    passed = _extract_passed(item, fallback_score=None)
    return (100.0 if passed else 0.0), metrics


def _extract_passed(item: dict[str, Any], fallback_score: float | None = None, pass_threshold: float = 70.0) -> bool:
    for key in ("pass", "passed", "success", "ok"):
        if key in item and isinstance(item[key], bool):
            return item[key]
    if item.get("error"):
        return False
    graders = item.get("graders")
    if isinstance(graders, list) and graders:
        active = [g for g in graders if isinstance(g, dict) and not (g.get("details") or {}).get("skipped")]
        if active:
            # ds-eval deterministic graders: require core deterministic checks or overall >= threshold
            if fallback_score is not None:
                return fallback_score >= pass_threshold and all(
                    g.get("passed", True) for g in active if g.get("name") in ("ds_compliance", "reliability")
                )
            return all(bool(g.get("passed", False)) for g in active)
    if fallback_score is not None:
        return fallback_score >= pass_threshold
    return False


def _extract_note(item: dict[str, Any]) -> str:
    for key in ("note", "reason", "reasoning", "summary", "error", "message"):
        v = item.get(key)
        if isinstance(v, str) and v.strip():
            return v.strip()
    grading = item.get("gradingResult")
    if isinstance(grading, dict) and isinstance(grading.get("reason"), str):
        return grading["reason"].strip()
    graders = item.get("graders")
    if isinstance(graders, list):
        failed = [
            f"{g.get('name')}: {g.get('reasoning')}"
            for g in graders
            if isinstance(g, dict)
            and not g.get("passed", True)
            and not (g.get("details") or {}).get("skipped")
            and g.get("reasoning")
        ]
        if failed:
            return "; ".join(failed[:2])
        notes = [
            f"{g.get('name')}: {g.get('reasoning')}"
            for g in graders
            if isinstance(g, dict) and not (g.get("details") or {}).get("skipped") and g.get("reasoning")
        ]
        if notes:
            return notes[0]
    return ""


def _extract_usage(item: dict[str, Any]) -> tuple[int, float, float]:
    tokens = _to_int(item.get("tokens"))
    cost = _to_float(item.get("cost_usd", item.get("cost")))
    latency = _to_float(item.get("latency_ms", item.get("latencyMs", item.get("duration_ms"))))

    gen = item.get("generation")
    if isinstance(gen, dict):
        if not tokens:
            tokens = _to_int(gen.get("total_tokens")) or (
                _to_int(gen.get("input_tokens")) + _to_int(gen.get("output_tokens"))
            )
        if not cost:
            cost = _to_float(gen.get("cost_usd", gen.get("cost")))
        if not latency:
            latency = _to_float(gen.get("latency_ms", gen.get("latencyMs")))

    resp = item.get("response")
    if isinstance(resp, dict):
        usage = resp.get("tokenUsage") or resp.get("usage")
        if isinstance(usage, dict) and not tokens:
            tokens = _to_int(usage.get("total", usage.get("total_tokens"))) or (
                _to_int(usage.get("prompt", usage.get("prompt_tokens")))
                + _to_int(usage.get("completion", usage.get("completion_tokens")))
            )
    return tokens, cost, latency


def _build_case_from_dict(item: dict[str, Any], index: int, base_dir: Path | None = None) -> CaseResult:
    case_id = str(
        item.get("id")
        or item.get("case_id")
        or item.get("name")
        or item.get("testIdx")
        or f"case-{index + 1:03d}"
    )

    # Handle explicit `trials` array inside a case
    raw_trials = item.get("trials")
    if isinstance(raw_trials, list) and raw_trials:
        trials: list[TrialResult] = []
        for tr in raw_trials:
            if not isinstance(tr, dict):
                continue
            sc, met = _extract_primary_score(tr)
            ps = _extract_passed(tr, fallback_score=sc)
            tk, cs, lt = _extract_usage(tr)
            trials.append(
                TrialResult(
                    passed=ps,
                    score=sc,
                    tokens=tk,
                    cost_usd=cs,
                    latency_ms=lt,
                    note=_extract_note(tr),
                    metrics=met,
                )
            )
        if trials:
            return _aggregate_trials(case_id, trials, item, base_dir)

    score, metrics = _extract_primary_score(item)
    passed = _extract_passed(item, fallback_score=score)
    tokens, cost, latency = _extract_usage(item)
    screenshot = item.get("screenshot")
    if isinstance(screenshot, str) and base_dir and not Path(screenshot).is_absolute():
        cand = base_dir / screenshot
        if cand.exists():
            screenshot = str(cand)

    return CaseResult(
        id=case_id,
        passed=passed,
        score=score,
        tokens=tokens,
        cost_usd=cost,
        latency_ms=latency,
        category=_infer_category(case_id, item),
        title=str(item.get("title") or ""),
        note=_extract_note(item),
        metrics=metrics,
        screenshot=screenshot if isinstance(screenshot, str) else None,
        raw=item,
    )


def _aggregate_trials(
    case_id: str,
    trials: list[TrialResult],
    meta_item: dict[str, Any],
    base_dir: Path | None = None,
) -> CaseResult:
    n = len(trials)
    mean_score = round(sum(t.score for t in trials) / n, 2)
    pass_rate = sum(1 for t in trials if t.passed) / n
    passed = pass_rate >= 0.5
    mean_tokens = int(round(sum(t.tokens for t in trials) / n))
    mean_cost = round(sum(t.cost_usd for t in trials) / n, 6)
    mean_latency = round(sum(t.latency_ms for t in trials) / n, 2)

    all_keys = {k for t in trials for k in t.metrics}
    agg_metrics = {
        k: round(sum(t.metrics[k] for t in trials if k in t.metrics) / sum(1 for t in trials if k in t.metrics), 2)
        for k in sorted(all_keys)
    }

    note = meta_item.get("note") or next((t.note for t in trials if not t.passed and t.note), "") or next(
        (t.note for t in trials if t.note), ""
    )
    screenshot = meta_item.get("screenshot")
    if isinstance(screenshot, str) and base_dir and not Path(screenshot).is_absolute():
        cand = base_dir / screenshot
        if cand.exists():
            screenshot = str(cand)

    return CaseResult(
        id=case_id,
        passed=passed,
        score=mean_score,
        tokens=mean_tokens,
        cost_usd=mean_cost,
        latency_ms=mean_latency,
        category=_infer_category(case_id, meta_item),
        title=str(meta_item.get("title") or ""),
        note=str(note),
        metrics=agg_metrics,
        screenshot=screenshot if isinstance(screenshot, str) else None,
        trials=trials,
        raw=meta_item,
    )


def _merge_case_list(items: list[dict[str, Any]], base_dir: Path | None = None) -> dict[str, CaseResult]:
    """Build case map, automatically grouping duplicate IDs into multi-trial CaseResults."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    order: list[str] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        cid = str(
            item.get("id")
            or item.get("case_id")
            or item.get("name")
            or (f"case-{item['testIdx'] + 1:03d}" if "testIdx" in item else f"case-{idx + 1:03d}")
        )
        if cid not in grouped:
            grouped[cid] = []
            order.append(cid)
        grouped[cid].append(item)

    cases: dict[str, CaseResult] = {}
    for idx, cid in enumerate(order):
        group = grouped[cid]
        if len(group) == 1:
            cases[cid] = _build_case_from_dict(group[0], idx, base_dir)
        else:
            trials: list[TrialResult] = []
            for item in group:
                sc, met = _extract_primary_score(item)
                ps = _extract_passed(item, fallback_score=sc)
                tk, cs, lt = _extract_usage(item)
                trials.append(
                    TrialResult(
                        passed=ps,
                        score=sc,
                        tokens=tk,
                        cost_usd=cs,
                        latency_ms=lt,
                        note=_extract_note(item),
                        metrics=met,
                    )
                )
            cases[cid] = _aggregate_trials(cid, trials, group[-1], base_dir)
    return cases


def _load_promptfoo(data: dict[str, Any], path: Path, label: str | None) -> RunArtifact:
    results = data.get("results", {})
    rows = results.get("results", []) if isinstance(results, dict) else []
    normalized: list[dict[str, Any]] = []
    prompt_text: str | None = None
    model: str | None = None
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        if prompt_text is None and isinstance(row.get("prompt"), dict):
            prompt_text = row["prompt"].get("raw")
        if model is None and isinstance(row.get("provider"), dict):
            model = row["provider"].get("id") or row["provider"].get("label")
        vars_obj = row.get("vars") or {}
        cid = (
            row.get("testCase", {}).get("description")
            or vars_obj.get("id")
            or vars_obj.get("case")
            or f"test-{row.get('testIdx', idx) + 1:03d}"
        )
        raw_score = _to_float(row.get("score"), 1.0 if row.get("success") else 0.0)
        normalized.append(
            {
                "id": str(cid),
                "pass": bool(row.get("success", raw_score >= 0.7)),
                "score": _normalize_score(raw_score),
                "cost_usd": _to_float(row.get("cost")),
                "latency_ms": _to_float(row.get("latencyMs")),
                "response": row.get("response"),
                "gradingResult": row.get("gradingResult"),
                "category": str(vars_obj.get("category") or "promptfoo"),
            }
        )
    return RunArtifact(
        label=label or path.stem,
        source_format="promptfoo",
        cases=_merge_case_list(normalized, path.parent),
        prompt_text=prompt_text,
        model=model,
        created_at=data.get("timestamp"),
        source_path=str(path),
    )


def _load_ds_eval_dir(run_dir: Path, label: str | None) -> RunArtifact:
    report_json = run_dir / "report.json"
    prompt_text: str | None = None
    for cand in sorted(run_dir.glob("*/prompt.md")):
        prompt_text = cand.read_text(encoding="utf-8", errors="replace")
        break

    if report_json.exists():
        art = _load_json_file(report_json, label=label or run_dir.name)
        art.source_format = "ds-eval-dir"
        if not art.prompt_text and prompt_text:
            art.prompt_text = prompt_text
        # Attach screenshots if present in case dirs
        for cid, case in art.cases.items():
            if not case.screenshot:
                for ext in ("png", "jpg", "jpeg", "webp"):
                    shot = run_dir / cid / f"screenshot.{ext}"
                    if shot.exists():
                        case.screenshot = str(shot)
                        break
        return art

    items: list[dict[str, Any]] = []
    for res_file in sorted(run_dir.glob("*/result.json")):
        obj = json.loads(res_file.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            for ext in ("png", "jpg", "jpeg", "webp"):
                shot = res_file.parent / f"screenshot.{ext}"
                if shot.exists():
                    obj.setdefault("screenshot", str(shot))
                    break
            items.append(obj)
    if not items:
        raise ValueError(f"No report.json or */result.json found in directory: {run_dir}")
    return RunArtifact(
        label=label or run_dir.name,
        source_format="ds-eval-dir",
        cases=_merge_case_list(items, run_dir),
        prompt_text=prompt_text,
        source_path=str(run_dir),
    )


def _load_jsonl_file(path: Path, label: str | None) -> RunArtifact:
    items: list[dict[str, Any]] = []
    for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        s = line.strip()
        if not s:
            continue
        obj = json.loads(s)
        if not isinstance(obj, dict):
            raise ValueError(f"{path}:{lineno} must be a JSON object")
        items.append(obj)
    return RunArtifact(
        label=label or path.stem,
        source_format="jsonl",
        cases=_merge_case_list(items, path.parent),
        source_path=str(path),
    )


def _load_json_file(path: Path, label: str | None) -> RunArtifact:
    data = json.loads(path.read_text(encoding="utf-8"))

    # Promptfoo format
    if isinstance(data, dict) and isinstance(data.get("results"), dict) and isinstance(data["results"].get("results"), list):
        return _load_promptfoo(data, path, label)

    # ds-eval report.json or wrapped object with cases/results
    if isinstance(data, dict):
        rows = data.get("cases") or data.get("results") or data.get("items")
        if not isinstance(rows, list):
            raise ValueError(f"{path}: unsupported JSON object (expected 'cases' or 'results' list)")
        fmt = "ds-eval" if ("design_system" in data or "aggregates" in data) else "json-object"
        model = data.get("model")
        if isinstance(data.get("model_config"), dict) and data["model_config"].get("label"):
            model = data["model_config"]["label"]
        return RunArtifact(
            label=label or str(data.get("run_id") or data.get("label") or path.stem),
            source_format=fmt,
            cases=_merge_case_list(rows, path.parent),
            prompt_text=data.get("prompt") if isinstance(data.get("prompt"), str) else None,
            prompt_path=data.get("prompt_path") if isinstance(data.get("prompt_path"), str) else None,
            model=str(model) if model else None,
            created_at=data.get("created_at") or data.get("timestamp"),
            source_path=str(path),
            metadata={k: v for k, v in data.items() if k not in ("cases", "results", "items")},
        )

    # Plain JSON array of cases (classic prompt-regress runs/v12.json format)
    if isinstance(data, list):
        return RunArtifact(
            label=label or path.stem,
            source_format="json-list",
            cases=_merge_case_list(data, path.parent),
            source_path=str(path),
        )

    raise ValueError(f"{path}: expected JSON list or object")


def resolve_prompt_to_run(prompt_path: Path) -> Path:
    """Resolve `prompts/v12.md` -> sibling `runs/v12.{json,jsonl}` or `runs/v12/`."""
    stem = prompt_path.stem
    search_roots = [prompt_path.parent.parent / "runs", prompt_path.parent / "runs", prompt_path.parent]
    for root in search_roots:
        for cand in (root / f"{stem}.json", root / f"{stem}.jsonl", root / stem):
            if cand.exists() and cand.resolve() != prompt_path.resolve():
                return cand
    raise FileNotFoundError(
        f"No matching run artifact found for prompt {prompt_path} "
        f"(looked for runs/{stem}.json, runs/{stem}.jsonl, or runs/{stem}/)"
    )


def load_run(
    target: str | Path,
    *,
    prompt_file: str | Path | None = None,
    label: str | None = None,
) -> RunArtifact:
    """Load an eval run from a file, directory, or prompt shortcut."""
    path = Path(target)
    if not path.exists():
        raise FileNotFoundError(f"Path does not exist: {path}")

    resolved_prompt_path: Path | None = Path(prompt_file) if prompt_file else None
    run_path = path

    # Prompt shortcut: .md / .txt / .mdc / .prompt resolves to sibling runs/<stem>.*
    if path.is_file() and path.suffix.lower() in (".md", ".txt", ".mdc", ".prompt"):
        if resolved_prompt_path is None:
            resolved_prompt_path = path
        run_path = resolve_prompt_to_run(path)
        label = label or path.stem

    if run_path.is_dir():
        art = _load_ds_eval_dir(run_path, label=label)
    elif run_path.suffix.lower() == ".jsonl":
        art = _load_jsonl_file(run_path, label=label)
    else:
        art = _load_json_file(run_path, label=label)

    # Auto-discover sibling prompt if not explicitly passed
    if resolved_prompt_path is None and art.prompt_text is None:
        for ext in (".md", ".txt", ".mdc"):
            cand = run_path.parent.parent / "prompts" / f"{run_path.stem}{ext}"
            if cand.exists():
                resolved_prompt_path = cand
                break

    if resolved_prompt_path is not None and resolved_prompt_path.exists():
        art.prompt_path = str(resolved_prompt_path)
        art.prompt_text = resolved_prompt_path.read_text(encoding="utf-8", errors="replace")

    return art
