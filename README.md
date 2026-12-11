# prompt-regress

Catch **silent prompt and eval regressions** before they ship.

Editing a system prompt, `CLAUDE.md`, `DESIGN.md`, or `.cursor/rules` almost never improves every screen at once. The average score goes up while two previously working flows quietly break. Averages hide that — `prompt-regress` surfaces every flipped case, separates real regressions from stochastic flakiness, and gates CI pull requests.

**Zero runtime dependencies** (pure Python 3.10+ stdlib). Works out of the box with **`ds-eval`**, **Promptfoo**, **JSONL**, and custom eval JSON.

---

## Why

- **Silent regression detection:** explicitly flags runs where the **mean score went up** while individual passing cases broke.
- **Universal format auto-detection:** point it at `ds-eval` run directories or `report.json`, Promptfoo output JSON, JSONL logs, or simple `runs/*.json` arrays.
- **Multi-trial flakiness awareness:** when a case is run multiple times (`trials` or repeated IDs), distinguishes genuine regressions from stochastic noise via a two-proportion z-test.
- **Prompt diff correlation:** attaches the unified diff and estimated token delta of the prompt/rules file alongside the case regressions.
- **CI gate & rich reports:** exit non-zero on budget breaches (`--max-regressions`, `--max-token-increase`, `--max-cost-increase`, `--max-latency-increase`) and emit **Terminal**, **GitHub PR Markdown**, **JSON**, or a **self-contained interactive HTML report** (with side-by-side screenshot diffs when available).
- **Run history & brittle cases:** scan a folder of runs to see pass-rate trends and which cases flip most often.

---

## Install

```bash
pip install git+https://github.com/AndrewAntoshkin/prompt-regress.git
```

Or run directly from a clone with zero dependencies:

```bash
python3 prompt_regress.py diff prompts/v12.md prompts/v13.md
```

---

## Quick start

### 1. Diff two prompt versions or eval runs

```bash
prompt-regress diff prompts/v12.md prompts/v13.md --prompt-diff
```

```text
v12 -> v13
  6 improved / 2 regressed / 8 unchanged
  pass    9/16 (56%) -> 13/16 (81%)
  score   66.2 -> 79.8 (+13.6)
  tokens  26270 -> 26230 (-0.2%)
  prompt  +2/-1 lines (~28 -> ~54 est. tokens, +26)

  ! Silent regression: mean score rose +13.6, but 2 case(s) regressed.

Regressed (2)
  REGRESS  delete-007          84.0 -> 61.0   -23.0 [pass->fail]  Confirm button lost its danger variant.
  REGRESS  profile-012         88.0 -> 58.0   -30.0 [pass->fail]  Avatar control became a raw button.

Improved (6)
  IMPROVE  select-001          38.0 -> 91.0   +53.0 [fail->pass]  Select with a label.
  IMPROVE  settings-002        44.0 -> 93.0   +49.0 [fail->pass]  Button and color token.
  ...
```

### 2. Gate CI pull requests

Fail the build (`exit 1`) if any case regresses or tokens/cost/latency exceed budget, and output a ready-to-post GitHub PR comment:

```bash
prompt-regress gate runs/v12.json runs/v13.json \
  --max-regressions 0 \
  --max-token-increase 15 \
  --format github-md \
  --out pr-comment.md
```

See [`examples/github-actions-gate.yml`](examples/github-actions-gate.yml) for a drop-in GitHub Actions workflow.

### 3. Generate a standalone interactive HTML report

```bash
prompt-regress diff prompts/v12.md prompts/v13.md --format html --out report.html
```

Produces one self-contained `.html` file (dark & light mode, interactive status filters, case search, unified prompt diff, category breakdown, and side-by-side screenshots if present in the run).

### 4. Track history & chronically brittle cases

```bash
prompt-regress history runs/
```

Shows pass-rate and mean-score sparklines across all runs plus a ranked list of cases that keep flipping.

### 5. Wrap any external eval command (`run`)

Run any eval script (`ds-eval`, `promptfoo`, `pytest`, custom runner) 1..N times against a prompt file and store a normalized artifact:

```bash
prompt-regress run \
  --prompt prompts/v14.md \
  --cmd "ds-eval run --prompt {prompt} --out {out}" \
  --trials 3 \
  --out runs/v14.json
```

---

## Supported input formats

`prompt-regress` auto-detects the input format — no adapters or config files required:

| Input | Example |
|---|---|
| **`ds-eval` run directory** | `prompt-regress diff runs/fixture-bad runs/fixture-good` |
| **`ds-eval` `report.json`** | `prompt-regress diff runs/a/report.json runs/b/report.json` |
| **Promptfoo JSON** | `prompt-regress diff pf-before.json pf-after.json` |
| **JSONL logs** | `prompt-regress diff eval-v1.jsonl eval-v2.jsonl` |
| **Simple JSON case list** | `prompt-regress diff runs/v12.json runs/v13.json` |
| **Prompt file shortcut** | `prompt-regress diff prompts/v12.md prompts/v13.md` *(resolves `runs/<stem>.*`)* |

Multi-trial runs are automatically recognized whenever a case contains a `"trials": [...]` array or multiple records share the same `"id"`.

---

## Development

```bash
pip install -e ".[dev]"
pytest -v
```

MIT License · Part of the [design-system & AI tooling suite](https://antoshkin.tech/en/projects).
