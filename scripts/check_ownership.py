#!/usr/bin/env python3
"""SubagentStop(implementer) hook：檔案所有權事後驗證。

平行執行的核心風險不是 git 衝突（worktree 已經解決），而是「以為不相交、其實相交」。
這裡比對 subagent 實際改的檔案與 plan 宣告的 owns。超出範圍即為規劃錯誤。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event, active_run, project_dir  # noqa: E402


def declared_owns(run):
    plan = run / "plan.md"
    if not plan.is_file():
        return None
    text = plan.read_text(encoding="utf-8", errors="ignore")
    return set(re.findall(r"[\w./-]+\.(?:py|sql|toml|yaml|yml|json|md|ipynb)", text))


def changed_files(cwd):
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=cwd, capture_output=True, text=True, timeout=20,
        ).stdout
    except Exception:
        return set()
    return {line[3:].strip() for line in out.splitlines() if len(line) > 3}


def main():
    event = read_event()
    run = active_run(event)
    if run is None:
        sys.exit(0)

    owns = declared_owns(run)
    if not owns:
        sys.exit(0)

    changed = changed_files(project_dir(event))
    # .agent/ 下的狀態檔不受所有權限制
    changed = {c for c in changed if not c.startswith(".agent/")}
    stray = {c for c in changed if c not in owns}

    if not stray:
        sys.exit(0)

    reason = (
        "檔案所有權檢查未通過。以下檔案被修改，但不在 plan.md 宣告的 owns 清單內：\n"
        + "\n".join(f"  - {s}" for s in sorted(stray))
        + "\n\n這代表 plan 階段的切分預測錯誤，平行安全性的前提不成立。\n"
        "請停止並回報：說明為何需要動到這些檔案，交由主 session 決定是否重新規劃。\n"
        "不要自行擴張範圍。"
    )
    print(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
