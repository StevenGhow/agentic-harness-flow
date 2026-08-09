#!/usr/bin/env python3
"""PreToolUse(Bash) hook：CLI 誤操作守衛。

**這不是 prod 屏障，不要當成 prod 屏障使用。**

第一層防線是憑證範圍（開發環境的 .env 不提供 prod 寫入帳密），第二層是
guard_env.py 的詞彙層規則與 profile 的 preflight。本守衛是第三層，只擋
CLI 上肉眼可見的誤操作。

結構性極限：它讀的是 Bash 命令字串，而主要的資料庫存取路徑
（`uv run python etl/load.py` 呼叫內部封裝套件）把目標藏在 process 環境裡，
命令字串裡根本不存在那個資訊。再多的正則也看不穿，那是 preflight 的職責。

它實際做的三件事：
1. 目標 database 名稱不符合測試庫白名單就拒絕（僅限 SQL 寫在命令列的情形）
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
# G4：舊版把 --database 和限定表名塞進同一條正則，結尾的 \. 讓 --database
# 分支永遠 match 不到（`--database=test_md ` 後面是空白不是點），等於死碼。
# 拆成兩條：限定表名需要點，連線旗標不需要。
QUALIFIED_DB = re.compile(r"\b(?:FROM|INTO|UPDATE|TABLE)\s+([A-Za-z_][A-Za-z0-9_]*)\.", re.I)
EXPLICIT_DB = re.compile(
    r"""(?:--database[= ]\s*|\bUSE\s+)["'`]?([A-Za-z_][A-Za-z0-9_]*)""", re.I
)

CLIENT = re.compile(
    r"\b(clickhouse-client|clickhouse\s+client|clickhouse-local|mysql|mysqlsh|mycli|"
    r"mysqlimport|mysqldump)\b",
    re.I,
)
# G8：本身就是寫入動作，命令字串裡不會出現 INSERT 之類的關鍵字
WRITE_CLIENT = re.compile(r"\bmysqlimport\b", re.I)
# G5：SQL 由檔案、pipe 或 heredoc 餵入時，命令字串裡看不到任何 SQL
OPAQUE_INPUT = re.compile(r"(<<-?\s*['\"]?\w+|<\s*\S+\.sql\b|\|\s*(?:\S*/)?(?:clickhouse|mysql)\S*)", re.I)


def main():
    event = read_event()
    cmd = (event.get("tool_input") or {}).get("command", "")
    if not cmd:
        allow()

    looks_like_sql = CLIENT.search(cmd) or DDL.search(cmd) or WRITE.search(cmd)
    if not looks_like_sql:
        allow()

    pattern = os.environ.get("CLAUDE_PLUGIN_OPTION_TEST_DB_MARKER_PATTERN", r"^(test|dev|stg)_")

    if WRITE.search(cmd) or DDL.search(cmd) or WRITE_CLIENT.search(cmd):
        targets = QUALIFIED_DB.findall(cmd) + EXPLICIT_DB.findall(cmd)
        bad = [t for t in targets if not re.match(pattern, t, re.I)]
        if bad or not targets:
            deny(
                "寫入 / DDL 被 AgentLoop 攔截。\n"
                f"目標 database {bad or '無法辨識'} 不符合測試庫白名單 /{pattern}/。\n"
                "請確認：(1) 連線資訊來自環境變數且指向測試庫；"
                "(2) 已執行守衛斷言確認實際連上的是測試環境（查 _agent_env 標記表）。\n"
                "Prod 寫入永久禁止，沒有解鎖選項。需要建表請產出 migration 檔交由人執行。"
            )

    if CLIENT.search(cmd) and OPAQUE_INPUT.search(cmd):
        ask(
            "SQL 由檔案、pipe 或 heredoc 餵入，本守衛看不到實際內容，無法判斷它會寫到哪裡。\n"
            "請先確認該 SQL 的目標為測試環境，或改成把 SQL 直接寫在命令列上以便檢查。"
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
