"""Self-contained single-file HTML visual report generator (zero external dependencies)."""

from __future__ import annotations

import base64
import html
import json
import mimetypes
from pathlib import Path

from .models import DiffReport, GateResult
from .render_json import report_to_dict


def _embed_image(path_str: str | None) -> str | None:
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists() or not p.is_file() or p.stat().st_size > 2_500_000:
        return None
    mime, _ = mimetypes.guess_type(str(p))
    mime = mime or "image/png"
    b64 = base64.b64encode(p.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def render_html(report: DiffReport, *, gate: GateResult | None = None) -> str:
    payload = report_to_dict(report, gate)

    # Attach optional base64 screenshots for visual diffing
    shots: dict[str, dict[str, str | None]] = {}
    for dc in report.cases:
        b_img = _embed_image(dc.before.screenshot if dc.before else None)
        a_img = _embed_image(dc.after.screenshot if dc.after else None)
        if b_img or a_img:
            shots[dc.id] = {"before": b_img, "after": a_img}
    payload["screenshots"] = shots

    title = html.escape(f"prompt-regress — {report.before.label} -> {report.after.label}")
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --bg: #0f1011; --surface: #17181a; --surface2: #1f2124; --line: rgba(255,255,255,0.09);
    --fg: #f3f2ee; --fg2: #a5a39e; --fg3: #71706b;
    --green: #4ade80; --green-bg: rgba(74,222,128,0.12);
    --red: #f87171; --red-bg: rgba(248,113,113,0.13);
    --yellow: #fbbf24; --yellow-bg: rgba(251,191,36,0.13);
    --blue: #60a5fa; --blue-bg: rgba(96,165,250,0.13);
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
  }}
  @media (prefers-color-scheme: light) {{
    :root {{
      --bg: #fafaf8; --surface: #ffffff; --surface2: #f3f2ee; --line: rgba(20,18,16,0.1);
      --fg: #181614; --fg2: #5b5752; --fg3: #837e78;
      --green: #15803d; --green-bg: rgba(21,128,61,0.1);
      --red: #b91c1c; --red-bg: rgba(185,28,28,0.1);
      --yellow: #b45309; --yellow-bg: rgba(180,83,9,0.1);
      --blue: #1d4ed8; --blue-bg: rgba(29,78,216,0.1);
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; background: var(--bg); color: var(--fg); font: 14px/1.5 var(--sans); -webkit-font-smoothing: antialiased; }}
  .wrap {{ max-width: 1020px; margin: 0 auto; padding: 40px 24px 72px; }}
  header {{ display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 24px; }}
  h1 {{ margin: 0; font-size: 22px; font-weight: 600; letter-spacing: -0.02em; }}
  .sub {{ color: var(--fg2); font-size: 13px; font-family: var(--mono); }}
  .pill {{ display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 500; }}
  .pill.pass {{ background: var(--green-bg); color: var(--green); }}
  .pill.fail {{ background: var(--red-bg); color: var(--red); }}
  .pill.warn {{ background: var(--yellow-bg); color: var(--yellow); }}
  .pill.info {{ background: var(--blue-bg); color: var(--blue); }}
  .pill.dim {{ background: var(--surface2); color: var(--fg2); }}
  .banner {{ margin: 0 0 20px; padding: 12px 16px; border-radius: 12px; border: 1px solid var(--line); background: var(--yellow-bg); color: var(--yellow); font-size: 13.5px; }}
  .banner.fail {{ background: var(--red-bg); color: var(--red); }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 28px; }}
  .card {{ padding: 14px 16px; border-radius: 12px; border: 1px solid var(--line); background: var(--surface); }}
  .card .k {{ font-size: 12px; color: var(--fg3); text-transform: uppercase; letter-spacing: 0.04em; }}
  .card .v {{ margin-top: 6px; font-size: 22px; font-weight: 600; font-variant-numeric: tabular-nums; letter-spacing: -0.02em; }}
  .card .d {{ margin-top: 2px; font-size: 12.5px; color: var(--fg2); font-variant-numeric: tabular-nums; }}
  .pos {{ color: var(--green); }} .neg {{ color: var(--red); }}
  .bar {{ display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; margin: 24px 0 14px; }}
  .filters {{ display: flex; flex-wrap: wrap; gap: 6px; }}
  .flt {{ border: 1px solid var(--line); background: var(--surface); color: var(--fg2); padding: 5px 11px; border-radius: 999px; font: inherit; font-size: 12.5px; cursor: pointer; }}
  .flt.on {{ background: var(--fg); color: var(--bg); border-color: var(--fg); }}
  input.q {{ border: 1px solid var(--line); background: var(--surface); color: var(--fg); padding: 6px 12px; border-radius: 999px; font: inherit; font-size: 13px; width: 220px; outline: none; }}
  table {{ width: 100%; border-collapse: collapse; border: 1px solid var(--line); border-radius: 12px; overflow: hidden; background: var(--surface); }}
  th, td {{ text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--line); vertical-align: top; }}
  th {{ font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--fg3); background: var(--surface2); font-weight: 500; }}
  tr:last-child td {{ border-bottom: 0; }}
  .cid {{ font-family: var(--mono); font-size: 13px; font-weight: 500; }}
  .cat {{ font-size: 11.5px; color: var(--fg3); }}
  .score-cell {{ font-variant-numeric: tabular-nums; white-space: nowrap; font-family: var(--mono); font-size: 13px; }}
  .note {{ color: var(--fg2); font-size: 13px; }}
  details.box {{ margin-top: 20px; border: 1px solid var(--line); border-radius: 12px; background: var(--surface); padding: 12px 16px; }}
  details.box summary {{ cursor: pointer; font-weight: 500; color: var(--fg); }}
  pre.diff {{ margin: 12px 0 0; padding: 12px; border-radius: 8px; background: var(--surface2); font: 12.5px/1.5 var(--mono); overflow-x: auto; }}
  pre.diff .add {{ color: var(--green); }} pre.diff .del {{ color: var(--red); }} pre.diff .hunk {{ color: var(--blue); }}
  .shots {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 8px; }}
  .shots img {{ width: 100%; border-radius: 8px; border: 1px solid var(--line); }}
  .shots span {{ display: block; font-size: 11px; color: var(--fg3); margin-bottom: 4px; }}
  .cats {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 20px; }}
  .cat-chip {{ padding: 6px 11px; border-radius: 10px; border: 1px solid var(--line); background: var(--surface); font-size: 12.5px; font-variant-numeric: tabular-nums; }}
</style>
</head>
<body>
<div class="wrap" id="app"></div>
<script>
const D = {data_json};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c]));
const fmtD = (n, d=1) => (n >= 0 ? "+" : "") + Number(n).toFixed(d);
const app = document.getElementById("app");

let activeFilter = "all";
let query = "";

function render() {{
  const s = D.summary, b = D.before, a = D.after;
  const gateBadge = D.gate
    ? `<span class="pill ${{D.gate.passed ? "pass" : "fail"}}">Gate ${{D.gate.passed ? "PASSED" : "FAILED"}}</span>`
    : "";

  let banners = "";
  if (s.silent_regression) {{
    banners += `<div class="banner"><strong>Silent regression detected:</strong> Mean score rose ${{fmtD(s.mean_score_delta)}}, but <strong>${{s.regressed}}</strong> case(s) regressed.</div>`;
  }}
  if (D.gate && !D.gate.passed) {{
    banners += `<div class="banner fail"><strong>Gate violations:</strong><ul>` +
      D.gate.violations.map(v => `<li><strong>${{esc(v.rule)}}:</strong> ${{esc(v.message)}}</li>`).join("") + `</ul></div>`;
  }}

  const cards = [
    {{ k: "Pass rate", v: `${{(a.pass_rate*100).toFixed(0)}}%`, d: `${{b.pass_count}}/${{b.case_count}} &rarr; ${{a.pass_count}}/${{a.case_count}} (${{fmtD(s.pass_rate_delta*100)}} pp)`, cls: s.pass_rate_delta > 0 ? "pos" : (s.pass_rate_delta < 0 ? "neg" : "") }},
    {{ k: "Mean score", v: a.mean_score.toFixed(1), d: `${{b.mean_score.toFixed(1)}} &rarr; ${{a.mean_score.toFixed(1)}} (${{fmtD(s.mean_score_delta)}})`, cls: s.mean_score_delta > 0 ? "pos" : (s.mean_score_delta < 0 ? "neg" : "") }},
    {{ k: "Regressed / Improved", v: `<span class="${{s.regressed ? "neg" : ""}}">${{s.regressed}}</span> / <span class="${{s.improved ? "pos" : ""}}">${{s.improved}}</span>`, d: `${{s.flaky}} flaky · ${{s.unchanged}} unchanged`, cls: "" }},
    {{ k: "Tokens", v: a.total_tokens.toLocaleString(), d: `${{b.total_tokens.toLocaleString()}} &rarr; ${{a.total_tokens.toLocaleString()}}` + (s.token_delta_pct !== null ? ` (${{fmtD(s.token_delta_pct)}}%)` : ""), cls: "" }},
  ];

  const catsHtml = (D.categories && D.categories.length > 1)
    ? `<div class="cats">` + D.categories.map(c =>
        `<div class="cat-chip"><strong>${{esc(c.category)}}</strong> &nbsp;${{c.mean_score_before.toFixed(0)}}&rarr;${{c.mean_score_after.toFixed(0)}} ` +
        `<span class="pos">+${{c.improved}}</span> <span class="neg">-${{c.regressed}}</span></div>`
      ).join("") + `</div>`
    : "";

  const counts = {{
    all: D.cases.length,
    regressed: s.regressed,
    improved: s.improved,
    flaky: s.flaky,
    unchanged: s.unchanged,
  }};
  const filters = ["all","regressed","improved","flaky","unchanged"].filter(k => k === "all" || counts[k] > 0);
  const filtered = D.cases.filter(c => {{
    if (activeFilter !== "all" && c.status !== activeFilter) return false;
    if (query) {{
      const hay = `${{c.id}} ${{c.category}} ${{c.after_note}} ${{c.before_note}}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }}
    return true;
  }});

  const statusPill = (st) => ({{
    regressed: '<span class="pill fail">regressed</span>',
    improved: '<span class="pill pass">improved</span>',
    flaky: '<span class="pill warn">flaky</span>',
    added: '<span class="pill info">added</span>',
    removed: '<span class="pill warn">removed</span>',
    unchanged: '<span class="pill dim">unchanged</span>',
  }}[st] || esc(st));

  const rows = filtered.map(c => {{
    const bp = c.before_pass === null ? "-" : (c.before_pass ? "pass" : "fail");
    const ap = c.after_pass === null ? "-" : (c.after_pass ? "pass" : "fail");
    const bs = c.before_score === null ? "-" : c.before_score.toFixed(1);
    const as = c.after_score === null ? "-" : c.after_score.toFixed(1);
    const dCls = c.score_delta > 0 ? "pos" : (c.score_delta < 0 ? "neg" : "");
    const shot = D.screenshots && D.screenshots[c.id];
    const shotHtml = shot ? `<div class="shots">${{shot.before ? `<div><span>Before</span><img src="${{shot.before}}"></div>` : ""}}${{shot.after ? `<div><span>After</span><img src="${{shot.after}}"></div>` : ""}}</div>` : "";
    return `<tr>
      <td><div class="cid">${{esc(c.id)}}</div><div class="cat">${{esc(c.category)}}</div></td>
      <td>${{statusPill(c.status)}}</td>
      <td class="score-cell">${{bp}} &rarr; ${{ap}}</td>
      <td class="score-cell">${{bs}} &rarr; ${{as}} <span class="${{dCls}}">(${{fmtD(c.score_delta)}})</span></td>
      <td class="note">${{esc(c.after_note || c.before_note)}}${{shotHtml}}</td>
    </tr>`;
  }}).join("");

  let promptHtml = "";
  if (D.prompt_diff && D.prompt_diff.unified_diff) {{
    const pd = D.prompt_diff;
    const diffLines = pd.unified_diff.split("\\n").map(ln => {{
      const e = esc(ln);
      if (ln.startsWith("+") && !ln.startsWith("+++")) return `<span class="add">${{e}}</span>`;
      if (ln.startsWith("-") && !ln.startsWith("---")) return `<span class="del">${{e}}</span>`;
      if (ln.startsWith("@@")) return `<span class="hunk">${{e}}</span>`;
      return e;
    }}).join("\\n");
    promptHtml = `<details class="box" open><summary>Prompt diff (+${{pd.lines_added}}/-${{pd.lines_removed}} lines · ~${{pd.est_tokens_before}} &rarr; ~${{pd.est_tokens_after}} est. tokens)</summary><pre class="diff">${{diffLines}}</pre></details>`;
  }}

  app.innerHTML = `
    <header>
      <div><h1>prompt-regress</h1><div class="sub">${{esc(b.label)}} &rarr; ${{esc(a.label)}} · threshold &plusmn;${{s.threshold}}</div></div>
      ${{gateBadge}}
    </header>
    ${{banners}}
    <div class="grid">${{cards.map(c => `<div class="card"><div class="k">${{c.k}}</div><div class="v">${{c.v}}</div><div class="d ${{c.cls}}">${{c.d}}</div></div>`).join("")}}</div>
    ${{catsHtml}}
    ${{promptHtml}}
    <div class="bar">
      <div class="filters">${{filters.map(f => `<button class="flt ${{activeFilter===f?"on":""}}" data-f="${{f}}">${{f}} (${{counts[f]}})</button>`).join("")}}</div>
      <input class="q" type="search" placeholder="Filter cases..." value="${{esc(query)}}">
    </div>
    <table>
      <thead><tr><th>Case</th><th>Status</th><th>Pass</th><th>Score</th><th>Note</th></tr></thead>
      <tbody>${{rows || '<tr><td colspan="5" class="note">No matching cases.</td></tr>'}}</tbody>
    </table>
  `;

  app.querySelectorAll(".flt").forEach(btn => btn.onclick = () => {{ activeFilter = btn.dataset.f; render(); }});
  const inp = app.querySelector("input.q");
  inp.oninput = () => {{ query = inp.value.toLowerCase(); render(); const ni = app.querySelector("input.q"); ni.focus(); ni.setSelectionRange(ni.value.length, ni.value.length); }};
}}
render();
</script>
</body>
</html>
"""
