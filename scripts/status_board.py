#!/usr/bin/env python3
"""產生 .agent/STATUS.md —— 所有 run 的人類可讀總覽。

這是零依賴的觀測面：不需要 Telegram、不需要伺服器、不需要任何外部工具。
notify_cmd 只是它的可選擴充。
"""
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ICON = {"running": "🔵", "blocked": "🔴", "escalated": "🟠", "done": "🟢", "abandoned": "⚪"}


def main():
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    ad = root / ".agent"
    runs = ad / "runs"
    if not runs.is_dir():
        print("找不到 .agent/runs/", file=sys.stderr)
        return 1

    rows = []
    for d in sorted(runs.iterdir()):
        sp = d / "state.json"
        if not sp.is_file():
            continue
        try:
            st = json.loads(sp.read_text(encoding="utf-8"))
        except Exception:
            st = {}
        rows.append((
            d.name,
            str(st.get("phase", "?")),
            st.get("status", "?"),
            st.get("blocked_on", "") or "—",
            datetime.fromtimestamp(sp.stat().st_mtime).strftime("%m-%d %H:%M"),
        ))

    rows.sort(key=lambda r: r[4], reverse=True)
    out = ["# AgentLoop 狀態總覽", "",
           f"更新時間：{datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
           "| Run | 階段 | 狀態 | 待處理 | 最後更新 |", "|---|---|---|---|---|"]
    for name, phase, status, blocked, ts in rows:
        out.append(f"| `{name}` | {phase} | {ICON.get(status,'')} {status} | {blocked} | {ts} |")
    if not rows:
        out.append("| — | — | 尚無 run | — | — |")

    pending = [r for r in rows if r[2] in ("blocked", "escalated")]
    if pending:
        out += ["", "## 需要你處理", ""]
        for name, phase, status, blocked, _ in pending:
            out.append(f"- **{name}**（階段 {phase}）：{blocked}")
            out.append(f"  - 續跑：`/agentloop:resume {name}`")
            out.append(f"  - 流程圖：`.agent/runs/{name}/plan.html`")

    (ad / "STATUS.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(ad / "STATUS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
