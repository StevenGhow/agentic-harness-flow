#!/usr/bin/env python3
"""SessionStart hook：注入接手所需的必讀清單與精簡狀態。

機制說明：SessionStart 的 stdout 純文字會被注入模型 context，且**上限 10,000 字元**。
因此這裡只注入「指標與最小狀態」，全文一律讓 agent 自己去讀檔——
把大檔塞進來會擠掉真正該留的東西。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event, agent_dir, active_run, load_state  # noqa: E402

MAX_CHARS = 9000


def main():
    event = read_event()
    ad = agent_dir(event)
    if not ad.is_dir():
        return  # 非 AgentLoop 專案，安靜退出

    lines = ["<agentloop-context>"]

    if not (ad / "profile.md").is_file():
        lines.append("本 repo 尚未建立 .agent/profile.md。若要使用 AgentLoop，請先執行 /agentloop:init-profile。")
        lines.append("</agentloop-context>")
        print("\n".join(lines))
        return

    run = active_run(event)
    if run is None:
        lines.append("本 repo 已啟用 AgentLoop，目前沒有進行中的 run。用 /agentloop:run 開始。")
        lines.append("</agentloop-context>")
        print("\n".join(lines))
        return

    st = load_state(run)
    lines += [
        f"進行中的 run：{run.name}",
        f"階段：{st.get('phase', '未知')}　狀態：{st.get('status', '未知')}",
        f"修正迭代次數：{st.get('fix_iteration', 0)}　規格已凍結：{st.get('spec_frozen', False)}",
    ]
    if st.get("blocked_on"):
        lines.append(f"⚠ 卡在：{st['blocked_on']}")

    lines += [
        "",
        "接手前必讀，依此順序（不要依賴記憶，一律讀檔）：",
        f"1. {run}/state.json",
        f"2. .agent/specs/{run.name}.md　← 驗收標準，權威來源",
        f"3. {run}/decisions.md　← 特別看「已排除的方案」，避免重踩",
        f"4. {run}/plan.md　← 找第一個未完成的 work_item",
        "5. .agent/profile.md",
        "",
        "紀律：每個階段結束立即更新 state.json 與 decisions.md；",
        "不得修改已凍結的 spec；不得刪除測試或放寬 assertion。",
        "</agentloop-context>",
    ]

    out = "\n".join(lines)
    print(out[:MAX_CHARS])


if __name__ == "__main__":
    main()
