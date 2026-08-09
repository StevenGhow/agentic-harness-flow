#!/usr/bin/env python3
"""PreToolUse(Bash) hook：資料庫寫入與危險查詢的守衛。

三件事：
1. Prod 寫入永久禁止 —— 目標 database 名稱不符合白名單就拒絕
2. DDL 一律要人工確認
3. 無 LIMIT 的大表查詢要人工確認（防止一次把記憶體吃光）

設計原則：這些是機制不是叮嚀。跑到第 90 分鐘、context 壓縮過兩次之後，
prompt 裡的「請小心」早就不在模型的注意力範圍內了。
"""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event, allow, deny, ask  # noqa: E402

DDL = re.compile(r"\b(CREATE|ALTER|DROP|TRUNCATE|RENAME)\s+(TABLE|DATABASE|INDEX|VIEW|DICTIONARY)\b", re.I)
WRITE = re.compile(r"\b(INSERT\s+INTO|UPDATE\s+\w|DELETE\s+FROM|REPLACE\s+INTO|ATTACH|DETACH)\b", re.I)
SELECT_STAR = re.compile(r"SELECT\s+\*", re.I)
HAS_LIMIT = re.compile(r"\bLIMIT\s+\d+", re.I)
DB_HINT = re.compile(r"(?:--database[= ]|USE\s+|FROM\s+|INTO\s+)([A-Za-z_][A-Za-z0-9_]*)\.", re.I)
CLIENT = re.compile(r"\b(clickhouse-client|clickhouse\s+client|mysql|mysqlsh|mycli)\b", re.I)


def main():
    event = read_event()
    cmd = (event.get("tool_input") or {}).get("command", "")
    if not cmd:
        allow()

    looks_like_sql = CLIENT.search(cmd) or DDL.search(cmd) or WRITE.search(cmd)
    if not looks_like_sql:
        allow()

    pattern = os.environ.get("CLAUDE_PLUGIN_OPTION_TEST_DB_MARKER_PATTERN", r"^(test|dev|stg)_")

    if WRITE.search(cmd) or DDL.search(cmd):
        targets = DB_HINT.findall(cmd)
        bad = [t for t in targets if not re.match(pattern, t, re.I)]
        if bad or not targets:
            deny(
                "寫入 / DDL 被 AgentLoop 攔截。\n"
                f"目標 database {bad or '無法辨識'} 不符合測試庫白名單 /{pattern}/。\n"
                "請確認：(1) 連線資訊來自環境變數且指向測試庫；"
                "(2) 已執行守衛斷言確認實際連上的是測試環境（查 _agent_env 標記表）。\n"
                "Prod 寫入永久禁止，沒有解鎖選項。需要建表請產出 migration 檔交由人執行。"
            )

    if DDL.search(cmd):
        ask("這是 DDL，屬於不可逆操作（tripwire）。請人工確認後再執行。")

    if SELECT_STAR.search(cmd) and not HAS_LIMIT.search(cmd):
        ask(
            "查詢使用 SELECT * 且沒有 LIMIT。在 tick 這類大表上可能掃描數十億列並耗盡記憶體。\n"
            "建議：明確列出需要的欄位，加上 LIMIT，"
            "並在 ClickHouse 上設定 max_execution_time 與 max_memory_usage。"
        )

    allow()


if __name__ == "__main__":
    main()
