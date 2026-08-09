#!/usr/bin/env python3
"""從 plan.json + state.json 產生流程圖。

設計要點：
- **圖是 plan.json 的決定性投影，不是 LLM 自由繪製的。**
  若讓 agent 「畫一張圖說明計畫」，它畫的是它*描述*的計畫，不是寫定的計畫，
  兩者會悄悄分岔，而你會在 Gate 1 核可一個實際上不同的計畫。
- **完全自足，不載入任何外部資源。** 無 CDN、無 npm 依賴、無網路請求。
  用純 HTML + CSS 畫，避開 file:// 下的 CORS 限制與供應鏈風險。
- 進行中的 run 用 <meta refresh> 自動重載並以 sessionStorage 還原捲動位置；
  結案時移除 refresh，變成靜態報告。
"""
import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import agent_dir, active_run, load_state  # noqa: E402

PHASES = [
    ("0", "Intake"), ("1", "AC 定稿"), ("G1", "🚦 Gate 1"), ("2", "Plan"),
    ("3", "Implement"), ("4", "Self-verify"), ("5", "Review"), ("6", "Fix"),
    ("7", "Tracker"), ("8", "Summary"), ("G2", "🚦 Gate 2"),
]

STATUS_CLASS = {
    "done": "done", "running": "running", "blocked": "blocked",
    "failed": "failed", "todo": "todo", "skipped": "skipped",
}

CSS = """
:root{--bg:#0f1115;--fg:#e6e6e6;--muted:#8b93a7;--line:#2a2f3a;
--done:#2f855a;--running:#2b6cb0;--blocked:#b7791f;--failed:#c53030;--todo:#3a4152;--skip:#4a5568}
*{box-sizing:border-box}
body{margin:0;padding:24px;background:var(--bg);color:var(--fg);
font:14px/1.6 -apple-system,"Noto Sans TC",sans-serif}
h1{font-size:18px;margin:0 0 4px} h2{font-size:14px;color:var(--muted);
margin:28px 0 10px;text-transform:uppercase;letter-spacing:.08em}
.meta{color:var(--muted);font-size:12px;margin-bottom:8px}
.pipe{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.node{padding:6px 12px;border-radius:6px;border:1px solid var(--line);
background:var(--todo);font-size:13px;white-space:nowrap}
.node.done{background:var(--done)} .node.running{background:var(--running);
box-shadow:0 0 0 2px rgba(43,108,176,.35)} .node.blocked{background:var(--blocked)}
.node.failed{background:var(--failed)} .node.skipped{background:var(--skip);opacity:.55}
.arrow{color:var(--muted)}
.level{border-left:2px solid var(--line);margin:0 0 14px;padding:2px 0 2px 14px}
.level-label{color:var(--muted);font-size:11px;margin-bottom:6px}
.group{display:flex;flex-wrap:wrap;gap:10px}
.card{border:1px solid var(--line);border-radius:8px;padding:10px 12px;
min-width:210px;max-width:320px;background:#161a22}
.card.done{border-color:var(--done)} .card.running{border-color:var(--running)}
.card.blocked{border-color:var(--blocked)} .card.failed{border-color:var(--failed)}
.card h3{margin:0 0 4px;font-size:13px} .card .id{color:var(--muted);font-size:11px}
.tag{display:inline-block;font-size:11px;padding:1px 6px;border-radius:4px;
border:1px solid var(--line);margin:4px 4px 0 0;color:var(--muted)}
.tag.db{border-color:var(--blocked);color:#e6b455}
.tag.par{border-color:var(--running);color:#7fb3e8}
ul.owns{margin:6px 0 0;padding-left:16px;color:var(--muted);font-size:12px}
.dep{color:var(--muted);font-size:11px;margin-top:6px}
.empty{color:var(--muted)}
"""

JS = """
(function(){var k='agentloop-scroll-'+location.pathname;
var y=sessionStorage.getItem(k); if(y)window.scrollTo(0,parseInt(y,10));
window.addEventListener('scroll',function(){sessionStorage.setItem(k,String(window.scrollY))});})();
"""


def esc(s):
    return html.escape(str(s), quote=True)


def phase_status(code, state):
    order = [p[0] for p in PHASES]
    cur = str(state.get("phase", "0"))
    st = state.get("status", "running")
    if cur not in order:
        cur = "0"
    i, j = order.index(code), order.index(cur)
    if i < j:
        return "done"
    if i > j:
        return "todo"
    return {"blocked": "blocked", "escalated": "failed", "done": "done"}.get(st, "running")


def levels(items):
    """依 depends_on 做拓樸分層。有環時把剩下的全部丟進最後一層，不要無限迴圈。"""
    done, out, remaining = set(), [], {i["id"]: i for i in items}
    while remaining:
        layer = [i for i in remaining.values() if set(i.get("depends_on") or []) <= done]
        if not layer:
            out.append(list(remaining.values()))
            break
        out.append(layer)
        for i in layer:
            done.add(i["id"])
            remaining.pop(i["id"], None)
    return out


def render(plan, state, run_id, live):
    items = plan.get("work_items", [])
    parts = [
        "<!doctype html><html lang='zh-Hant'><head><meta charset='utf-8'>",
        f"<title>AgentLoop — {esc(run_id)}</title>",
    ]
    if live:
        parts.append("<meta http-equiv='refresh' content='5'>")
    parts += [f"<style>{CSS}</style></head><body>",
              f"<h1>{esc(plan.get('title') or run_id)}</h1>",
              f"<div class='meta'>run: {esc(run_id)} ・ 階段 {esc(state.get('phase','?'))} ・ "
              f"狀態 {esc(state.get('status','?'))} ・ 修正迭代 {esc(state.get('fix_iteration',0))}"
              + (" ・ 自動更新中（每 5 秒）" if live else " ・ 已結案") + "</div>"]

    if state.get("blocked_on"):
        parts.append(f"<div class='meta'>⚠ 卡在：{esc(state['blocked_on'])}</div>")

    parts.append("<h2>引擎階段</h2><div class='pipe'>")
    for idx, (code, label) in enumerate(PHASES):
        parts.append(f"<span class='node {phase_status(code, state)}'>{esc(label)}</span>")
        if idx < len(PHASES) - 1:
            parts.append("<span class='arrow'>→</span>")
    parts.append("</div>")

    parts.append("<h2>工作項 DAG</h2>")
    if not items:
        parts.append("<p class='empty'>plan.json 尚無 work_items。</p>")
    for n, layer in enumerate(levels(items), 1):
        groups = sorted({i.get("parallel_group") for i in layer if i.get("parallel_group")})
        note = f"（可平行：{', '.join(map(str, groups))}）" if groups else ""
        parts.append(f"<div class='level'><div class='level-label'>第 {n} 層{note}</div><div class='group'>")
        for it in layer:
            cls = STATUS_CLASS.get(it.get("status", "todo"), "todo")
            parts.append(f"<div class='card {cls}'><div class='id'>{esc(it['id'])}</div>"
                         f"<h3>{esc(it.get('title', ''))}</h3>")
            if it.get("parallel_group"):
                parts.append(f"<span class='tag par'>並行組 {esc(it['parallel_group'])}</span>")
            if it.get("db_write"):
                parts.append("<span class='tag db'>DB 寫入・不可並行</span>")
            owns = it.get("owns") or []
            if owns:
                parts.append("<ul class='owns'>" + "".join(f"<li>{esc(o)}</li>" for o in owns[:6])
                             + (f"<li>…共 {len(owns)} 個檔案</li>" if len(owns) > 6 else "") + "</ul>")
            if it.get("depends_on"):
                parts.append(f"<div class='dep'>依賴：{esc(', '.join(it['depends_on']))}</div>")
            parts.append("</div>")
        parts.append("</div></div>")

    parts.append(f"<script>{JS}</script></body></html>")
    return "".join(parts)


def mermaid(plan):
    lines = ["flowchart TD"]
    for it in plan.get("work_items", []):
        lines.append(f'    {it["id"]}["{it["id"]}: {it.get("title","")}"]')
    for it in plan.get("work_items", []):
        for d in it.get("depends_on") or []:
            lines.append(f"    {d} --> {it['id']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    event = {}
    if not sys.stdin.isatty():
        try:
            raw = sys.stdin.read()
            event = json.loads(raw) if raw.strip() else {}
        except Exception:
            event = {}

    if not agent_dir(event).is_dir():
        return
    run = active_run(event)
    if run is None:
        return

    pj = run / "plan.json"
    if not pj.is_file():
        return
    try:
        plan = json.loads(pj.read_text(encoding="utf-8"))
    except Exception:
        return

    state = load_state(run)
    live = state.get("status") not in ("done", "abandoned")

    (run / "plan.html").write_text(render(plan, state, run.name, live), encoding="utf-8")
    (run / "plan.mmd").write_text(mermaid(plan), encoding="utf-8")

    if not args.quiet:
        print(run / "plan.html")


if __name__ == "__main__":
    main()
