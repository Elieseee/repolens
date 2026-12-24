"""Standalone, zero-CDN, XSS-safe interactive HTML audit dashboard generator."""

from __future__ import annotations

import html
import math
from pathlib import Path

from repolens.diagram import generate_mermaid
from repolens.models import ScanResult

_STYLE = """
:root{
  --bg:#070b14;--surface:#0d1424;--surface2:#121c33;--border:#1e293b;
  --text:#f1f5f9;--muted:#94a3b8;--dim:#64748b;
  --cyan:#22d3ee;--green:#34d399;--amber:#f59e0b;--red:#f43f5e;
  --sans:Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
  --mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
}
*{box-sizing:border-box;margin:0;padding:0;scrollbar-width:thin;scrollbar-color:#334155 #0b1220}
body{
  background:var(--bg);color:var(--text);font-family:var(--sans);line-height:1.5;padding:28px 20px
}
.container{max-width:1180px;margin:0 auto;display:flex;flex-direction:column;gap:20px}
.hero{
  display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:24px;
  padding:26px 28px;border-radius:14px;background:var(--surface);border:1px solid var(--border);
}
.eyebrow{
  font-family:var(--mono);font-size:11px;letter-spacing:.12em;text-transform:uppercase;
  color:var(--cyan);margin-bottom:6px
}
h1{font-size:28px;font-weight:800;letter-spacing:-.02em}
.subtitle{color:var(--muted);font-size:14px;margin-top:4px}
.ring-wrap{display:flex;align-items:center;gap:16px}
.ring-meta{display:flex;flex-direction:column;gap:2px}
.grade{font-family:var(--mono);font-size:28px;font-weight:800}
.grade-label{font-size:12px;color:var(--muted)}
.kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px}
.kpi{
  padding:16px 18px;border-radius:12px;background:var(--surface);border:1px solid var(--border)
}
.kpi-k{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--dim)}
.kpi-v{font-family:var(--mono);font-size:24px;font-weight:700;margin-top:4px}
.card{
  padding:20px 22px;border-radius:12px;background:var(--surface);border:1px solid var(--border);
  display:flex;flex-direction:column;gap:14px
}
.card-head{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px}
h2{font-size:15px;font-weight:700;letter-spacing:-.01em}
.checks-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}
.check-item{
  padding:12px 14px;border-radius:10px;background:var(--bg);border:1px solid var(--border);
  display:flex;flex-direction:column;gap:7px
}
.check-top{display:flex;align-items:center;justify-content:space-between;gap:8px}
.check-name{font-size:13px;font-weight:600}
.pill{
  font-family:var(--mono);font-size:10px;font-weight:700;padding:2px 8px;border-radius:999px
}
.pill-pass{background:rgba(52,211,153,.14);color:var(--green)}
.pill-warn{background:rgba(245,158,11,.16);color:var(--amber)}
.pill-fail{background:rgba(244,63,94,.16);color:var(--red)}
.track{height:6px;border-radius:999px;background:#1e293b;overflow:hidden}
.fill{height:100%;border-radius:999px}
.detail{font-size:12px;color:var(--muted)}
.lang-list{display:flex;flex-direction:column;gap:10px}
.lang-row{
  display:grid;grid-template-columns:130px 1fr 120px;align-items:center;gap:12px;font-size:12.5px
}
.lang-stats{font-family:var(--mono);font-size:11.5px;color:var(--muted);text-align:right}
.search-input{
  background:var(--bg);border:1px solid var(--border);color:var(--text);
  padding:6px 11px;border-radius:8px;font-size:12.5px;width:240px;outline:none
}
.search-input:focus{border-color:var(--cyan)}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{
  text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.05em;
  color:var(--dim);padding:9px 10px;border-bottom:1px solid var(--border)
}
td{padding:9px 10px;border-bottom:1px solid rgba(30,41,59,.65);vertical-align:top}
td code{font-family:var(--mono);font-size:12px;color:#e2e8f0}
.num{font-family:var(--mono);text-align:right}
.two-col{display:grid;grid-template-columns:1fr 1fr;gap:14px}
pre{
  background:var(--bg);border:1px solid var(--border);border-radius:10px;padding:14px;
  font-family:var(--mono);font-size:11.5px;color:#cbd5e1;overflow-x:auto;max-height:360px
}
.copy-btn{
  background:var(--surface2);border:1px solid var(--border);color:var(--cyan);
  padding:5px 11px;border-radius:7px;font-size:12px;font-weight:600;cursor:pointer
}
.copy-btn:hover{border-color:var(--cyan)}
.pass-box{
  padding:14px 16px;border-radius:10px;background:rgba(52,211,153,.1);
  border:1px solid rgba(52,211,153,.35);color:var(--green);font-size:13px;font-weight:600
}
.footer{text-align:center;font-size:12px;color:var(--dim);padding:8px 0 18px}
@media(max-width:860px){
  .two-col{grid-template-columns:1fr}.lang-row{grid-template-columns:100px 1fr 90px}
}
"""

_SCRIPT = """
(function(){
  var filter = document.getElementById("hotspot-filter");
  var rows = document.querySelectorAll(".hotspot-row");
  if (filter) {
    filter.addEventListener("input", function(){
      var q = filter.value.toLowerCase();
      rows.forEach(function(r){
        var text = (r.getAttribute("data-search") || "").toLowerCase();
        r.style.display = text.indexOf(q) !== -1 ? "" : "none";
      });
    });
  }
  var btn = document.getElementById("copy-mermaid");
  var src = document.getElementById("mermaid-code");
  if (btn && src && navigator.clipboard) {
    btn.addEventListener("click", function(){
      navigator.clipboard.writeText(src.textContent || "").then(function(){
        btn.textContent = "Copied";
        setTimeout(function(){ btn.textContent = "Copy Mermaid"; }, 1600);
      });
    });
  }
})();
"""


def _esc(text: str) -> str:
    return html.escape(text, quote=True)


def _score_color(score: int) -> str:
    if score >= 90:
        return "#34d399"
    if score >= 75:
        return "#f59e0b"
    return "#f43f5e"


def _render_score_ring(score: int, grade: str) -> str:
    radius = 42
    circumference = 2 * math.pi * radius
    offset = circumference * (1 - max(0, min(100, score)) / 100)
    color = _score_color(score)
    return (
        '<div class="ring-wrap">'
        '<svg width="104" height="104" viewBox="0 0 104 104" aria-label="Health score">'
        '<circle cx="52" cy="52" r="42" fill="none" stroke="#1e293b" stroke-width="9"/>'
        f'<circle cx="52" cy="52" r="42" fill="none" stroke="{color}" stroke-width="9" '
        f'stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{offset:.1f}" '
        'stroke-linecap="round" transform="rotate(-90 52 52)"/>'
        f'<text x="52" y="57" text-anchor="middle" fill="#f1f5f9" '
        f'font-family="ui-monospace,monospace" font-size="22" font-weight="800">{score}</text>'
        "</svg>"
        '<div class="ring-meta">'
        f'<span class="grade" style="color:{color}">{_esc(grade)}</span>'
        '<span class="grade-label">Health Score / 100</span>'
        "</div></div>"
    )


def _render_checks(result: ScanResult) -> str:
    items: list[str] = []
    for c in result.health.checks:
        if c.passed and c.score >= c.max_score:
            pill, bar_color = ("pill-pass", "PASS"), "#34d399"
        elif c.score > 0:
            pill, bar_color = ("pill-warn", "WARN"), "#f59e0b"
        else:
            pill, bar_color = ("pill-fail", "FAIL"), "#f43f5e"
        pct = (c.score / max(1.0, c.max_score)) * 100
        items.append(
            '<div class="check-item">'
            f'<div class="check-top"><span class="check-name">{_esc(c.category)}</span>'
            f'<span class="pill {pill[0]}">{pill[1]} {c.score:.1f}/{c.max_score:.0f}</span></div>'
            f'<div class="track"><div class="fill" style="width:{pct:.1f}%;'
            f'background:{bar_color}"></div></div>'
            f'<div class="detail">{_esc(c.detail)}</div>'
            "</div>"
        )
    return "".join(items)


def _render_languages(result: ScanResult) -> str:
    palette = ("#22d3ee", "#818cf8", "#34d399", "#f59e0b", "#fb923c", "#f43f5e", "#94a3b8")
    rows: list[str] = []
    for idx, lang in enumerate(result.languages[:8]):
        color = palette[idx % len(palette)]
        rows.append(
            '<div class="lang-row">'
            f"<span>{_esc(lang.language)}</span>"
            f'<div class="track"><div class="fill" style="width:{lang.percentage:.1f}%;'
            f'background:{color}"></div></div>'
            f'<span class="lang-stats">{lang.percentage:.1f}% · {lang.code_lines:,} LOC</span>'
            "</div>"
        )
    return "".join(rows)


def _render_hotspots(result: ScanResult) -> str:
    if not result.hotspots:
        return '<p class="detail">No functions detected in the scanned scope.</p>'
    rows: list[str] = []
    for fn in result.hotspots:
        search = _esc(f"{fn.name} {fn.file_path}")
        badge_cls = "pill-fail" if fn.cyclomatic_complexity > 15 else "pill-pass"
        rows.append(
            f'<tr class="hotspot-row" data-search="{search}">'
            f"<td><code>{_esc(fn.name)}</code></td>"
            f"<td><code>{_esc(fn.file_path)}:{fn.lineno}</code></td>"
            f'<td class="num"><span class="pill {badge_cls}">'
            f"CC={fn.cyclomatic_complexity}</span></td>"
            f'<td class="num">{fn.line_count}</td>'
            f'<td class="num">{fn.max_nesting}</td>'
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Function</th><th>Location</th>"
        '<th style="text-align:right">Complexity</th>'
        '<th style="text-align:right">Lines</th>'
        '<th style="text-align:right">Nesting</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def _render_security(result: ScanResult) -> str:
    if not result.security_findings:
        return '<div class="pass-box">0 secrets or dangerous code sinks detected.</div>'
    rows: list[str] = []
    for f in result.security_findings:
        pill = "pill-fail" if f.severity in ("CRITICAL", "HIGH") else "pill-warn"
        rows.append(
            "<tr>"
            f'<td><span class="pill {pill}">{_esc(f.severity)}</span></td>'
            f"<td><code>{_esc(f.rule_id)}</code></td>"
            f"<td><code>{_esc(f.file_path)}:{f.line}</code></td>"
            f"<td>{_esc(f.title)}</td>"
            f"<td><code>{_esc(f.snippet)}</code></td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>Severity</th><th>Rule</th><th>Location</th>"
        "<th>Title</th><th>Snippet (Redacted)</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def format_html(result: ScanResult) -> str:
    """Render a self-contained dark-mode HTML5 audit dashboard."""
    repo_name = _esc(Path(result.root).name or "repository")
    mermaid = _esc(generate_mermaid(result))
    tree = _esc(result.tree)
    sec_color = "#34d399" if not result.security_findings else "#f43f5e"

    return (
        "<!doctype html>\n"
        '<html lang="en"><head><meta charset="utf-8"/>'
        '<meta name="viewport" content="width=device-width,initial-scale=1"/>'
        f"<title>RepoLens Audit — {repo_name}</title>"
        f"<style>{_STYLE}</style></head><body><main class=\"container\">"
        '<header class="hero">'
        f'<div><div class="eyebrow">RepoLens v1.2.0 · Static Intelligence Report</div>'
        f"<h1>{repo_name}</h1>"
        f'<p class="subtitle">{result.total_files:,} files analyzed · '
        f"{result.total_code_lines:,} code lines · "
        f"{len(result.dependencies):,} internal dependency edges</p></div>"
        f"{_render_score_ring(result.health.score, result.health.grade)}"
        "</header>"
        '<section class="kpi-grid">'
        f'<div class="kpi"><div class="kpi-k">Files Scanned</div>'
        f'<div class="kpi-v">{result.total_files:,}</div></div>'
        f'<div class="kpi"><div class="kpi-k">Code Lines</div>'
        f'<div class="kpi-v">{result.total_code_lines:,}</div></div>'
        f'<div class="kpi"><div class="kpi-k">Security Findings</div>'
        f'<div class="kpi-v" style="color:{sec_color}">{len(result.security_findings)}</div></div>'
        f'<div class="kpi"><div class="kpi-k">Internal Dependencies</div>'
        f'<div class="kpi-v">{len(result.dependencies)}</div></div>'
        "</section>"
        '<section class="card"><h2>Engineering Health Checks</h2>'
        f'<div class="checks-grid">{_render_checks(result)}</div></section>'
        '<section class="card"><h2>Language Breakdown</h2>'
        f'<div class="lang-list">{_render_languages(result)}</div></section>'
        '<section class="card"><div class="card-head"><h2>Top Complexity Hotspots</h2>'
        '<input id="hotspot-filter" class="search-input" type="search" '
        'placeholder="Filter function or file..." aria-label="Filter complexity hotspots"/>'
        f"</div>{_render_hotspots(result)}</section>"
        f'<section class="card"><h2>Security Posture</h2>{_render_security(result)}</section>'
        '<section class="two-col">'
        '<div class="card"><div class="card-head"><h2>Architecture Graph (Mermaid)</h2>'
        '<button id="copy-mermaid" class="copy-btn" type="button">Copy Mermaid</button></div>'
        f'<pre id="mermaid-code">{mermaid}</pre></div>'
        '<div class="card"><h2>Repository Layout</h2>'
        f"<pre>{tree}</pre></div>"
        "</section>"
        '<footer class="footer">Generated deterministically by RepoLens v1.2.0 '
        "· Zero external assets or CDNs</footer>"
        f"</main><script>{_SCRIPT}</script></body></html>\n"
    )
