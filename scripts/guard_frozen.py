#!/usr/bin/env python3
"""PreToolUse(Edit|Write) hook：不變量保護。

擋兩種最常見的「作弊收斂」：
1. 改驗收標準去迎合已經寫出來的實作（改考卷來配合答案）
2. 刪測試 / 加 skip / 放寬 assertion 來讓測試變綠

這兩種行為都能滿足目標函數，只是滿足的方式錯了。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event, active_run, load_state, allow, deny, ask  # noqa: E402

WEAKEN = re.compile(r"@pytest\.mark\.(skip|xfail)|pytest\.skip\(|# ?type: ?ignore\b|assert True\b")


def main():
    event = read_event()
    ti = event.get("tool_input") or {}
    path = ti.get("file_path") or ti.get("path") or ""
    if not path:
        allow()

    run = active_run(event)
    state = load_state(run) if run else {}
    p = Path(path).as_posix()

    if "/.agent/specs/" in p or p.startswith(".agent/specs/"):
        if state.get("spec_frozen"):
            deny(
                "驗收標準已在 Gate 1 凍結，不得修改。\n"
                "若標準確實需要調整，停下來向使用者說明原因並請求解凍，"
                "不要為了讓實作通過而修改標準。"
            )

    new_text = (ti.get("new_string") or ti.get("content") or "")
    old_text = (ti.get("old_string") or "")

    if WEAKEN.search(new_text) and not WEAKEN.search(old_text):
        ask(
            "此編輯新增了 skip / xfail / type:ignore / assert True，屬於放寬驗證的行為。\n"
            "請說明為何無法真正修好，並取得人工核可。"
        )

    if old_text and "assert" in old_text and "assert" not in new_text:
        ask("此編輯移除了 assertion。測試數量與強度不得下降，請人工確認。")

    allow()


if __name__ == "__main__":
    main()
