#!/usr/bin/env python3
"""Stop hook：交棒檢查。

這是整套架構的生死線——把「落檔」從好習慣變成機制。
Session 結束前若沒更新 state.json / decisions.md，就擋下要求補寫。

重要：必須看 stop_hook_active，否則會造成無限迴圈。
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event, active_run, load_state, agent_dir  # noqa: E402

STALE_SECONDS = 900  # 15 分鐘內有更新即視為新鮮


def main():
    event = read_event()

    # 防止無限迴圈：若上一個 Stop hook 已經擋過一次，這次放行
    if event.get("stop_hook_active"):
        sys.exit(0)

    if not agent_dir(event).is_dir():
        sys.exit(0)

    run = active_run(event)
    if run is None:
        sys.exit(0)

    state = load_state(run)
    if state.get("status") in ("done", "abandoned"):
        sys.exit(0)

    now = time.time()
    missing = []

    sp = run / "state.json"
    if not sp.is_file():
        missing.append("state.json 不存在")
    elif now - sp.stat().st_mtime > STALE_SECONDS:
        missing.append("state.json 太久沒更新")

    dp = run / "decisions.md"
    if not dp.is_file():
        missing.append("decisions.md 不存在")
    elif now - dp.stat().st_mtime > STALE_SECONDS:
        missing.append("decisions.md 太久沒更新")

    if not missing:
        sys.exit(0)

    reason = (
        "AgentLoop 交棒檢查未通過：" + "、".join(missing) + "。\n"
        "結束前請完成落檔，否則下一個 session 接手時會失去進度：\n"
        f"1. 更新 {run}/state.json：phase、status、fix_iteration、blocked_on\n"
        f"2. 更新 {run}/decisions.md：本次做了什麼決定、**以及排除了哪些方案與原因**\n"
        "否定結論是續跑時最容易丟失也最昂貴的資訊，務必寫下來。"
    )
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
