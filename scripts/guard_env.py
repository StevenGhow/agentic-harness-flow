#!/usr/bin/env python3
"""PreToolUse(Bash + Edit/Write) hook：環境變數詞彙層守衛。

「連到哪一台」是執行期性質，命令字串裡沒有這個資訊，所以 Bash 層的正則
結構上就看不穿 `uv run python etl/load.py`。DEV_/PROD_ 前綴把它換成詞彙層
可見的性質——原始碼裡有沒有出現 PROD_——而詞彙層 grep 得到、hook 攔得到。
因此本守衛掛在 Edit/Write 上，agent 寫的每一行都必經。

三級規則（不對稱是刻意的）：
  PROD_ / prod flag  → deny，無例外。罕見且必然刻意，絕對規則不會腐爛
  碰 DB 但無 DEV_    → ask。舊專案與 debug 的常態，擋死等於裝上第一天就不能用
  帶 DEV_            → allow

本守衛為 fail-closed，與 read_event() 的整體 fail-open 取捨分開。絕對規則
不能建在會無聲放行的地基上。

**已知極限**：`uv run python etl/load.py` 這種完全不含 DB 線索的指令，Bash 層
無從判斷它會不會連資料庫，因此不會觸發 ask。這不是可以靠補正則解決的問題——
目標在 process 環境裡，不在命令字串裡。這一段由 profile 的 preflight 負責，
它在目標 process 內部執行，回報真實連上的 host 與 database。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import read_event_strict, allow, deny, ask  # noqa: E402

RULE = "AgentLoop 環境變數守衛"

PROD_TOKEN = re.compile(r"\bPROD_[A-Z0-9_]+")
DEV_TOKEN = re.compile(r"\bDEV_[A-Z0-9_]+")

# R4：引擎寫死 --prod 為唯一合法 token，另外兩種只是防呆
PROD_FLAG = re.compile(r"(?:^|\s)--prod(?:\s|=|$)|--env[= ]prod\b|--target[= ]prod\b", re.I)

# R3：動態組名會讓 PROD_ 不出現在原始碼裡，詞彙層檢查與 grep 同時失效。
# 只放行字面字串：os.environ["DEV_X"] / os.getenv('DEV_X')
DYNAMIC_ENV = re.compile(
    r"""(?:os\.environ\s*\[|os\.environ\.get\s*\(|os\.getenv\s*\()\s*(?!["'])"""
)

# 「這條指令碰得到 DB 嗎」——只用於 Bash 的 ask 分級，寧可寬鬆也不要誤報
DB_TOUCH = re.compile(
    r"\b(clickhouse-client|clickhouse\s+client|clickhouse-local|mysql|mysqlsh|mycli|"
    r"mysqlimport|mysqldump|alembic|dbt|clickhouse_connect|clickhouse_driver|"
    r"pymysql|MySQLdb|mysql\.connector|sqlalchemy|create_engine)\b",
    re.I,
)

# 舊專案殘留的未帶前綴連線變數（CLICKHOUSE_HOST、MYSQL_PASSWORD…）。
# 它們合法可用，但拿到什麼完全看 .env 裡放了什麼，命名慣例對它們沒有約束力。
DB_ENV_VAR = re.compile(
    r"\b([A-Z][A-Z0-9_]*_(?:HOST|PORT|USER|USERNAME|PASSWORD|PASSWD|DATABASE|DSN|URI|URL))\b"
)


def unprefixed_db_vars(text):
    """找出未帶 DEV_/PROD_ 前綴的連線變數名。"""
    return [v for v in DB_ENV_VAR.findall(text) if not v.startswith(("DEV_", "PROD_"))]

EDIT_TEXT_KEYS = ("content", "new_string", "new_str")


def text_from(event):
    """取出這次工具呼叫中，agent 實際要寫出去的文字。

    只看新增內容，不看 old_string——被刪掉的 PROD_ 不該擋。
    """
    tool = event.get("tool_name") or ""
    ti = event.get("tool_input") or {}
    if tool == "Bash":
        return tool, ti.get("command") or ""
    parts = [str(ti.get(k) or "") for k in EDIT_TEXT_KEYS]
    for edit in ti.get("edits") or []:
        if isinstance(edit, dict):
            parts.append(str(edit.get("new_string") or edit.get("new_str") or ""))
    return tool, "\n".join(p for p in parts if p)


def main():
    event = read_event_strict(RULE)
    tool, text = text_from(event)
    if not text.strip():
        allow()

    hit = PROD_TOKEN.search(text)
    if hit:
        deny(
            f"偵測到 {hit.group(0)}。agent 永遠不得寫出 PROD_ 開頭的環境變數名，此規則無例外。\n"
            "正式環境的連線只透過映射層取得，而映射層由人撰寫一次並列入凍結清單。\n"
            "若這是開發用途，請改用 DEV_ 前綴；若你認為確實需要動到映射層，請交由人處理。"
        )

    if tool == "Bash":
        hit = PROD_FLAG.search(text)
        if hit:
            deny(
                f"偵測到 prod flag（{hit.group(0).strip()}）。它會讓映射層改讀 PROD_ 變數，"
                "等同正式環境寫入，此規則無例外。\n"
                "需要對正式環境執行請交由人操作。"
            )

    hit = DYNAMIC_ENV.search(text)
    if hit:
        deny(
            "環境變數名必須是字面字串，禁止動態拼接。\n"
            f"偵測到：{hit.group(0).strip()}\n"
            "os.environ[prefix + \"MYSQL_USERNAME\"] 或 f-string 組名會讓 PROD_ 不出現在原始碼裡，"
            "使詞彙層守衛與 grep 同時失效——整套「不誤寫 prod」的保證正是建立在這條之上。\n"
            "請改寫成 os.environ[\"DEV_MYSQL_USERNAME\"] 這種字面形式。"
        )

    # R1：舊專案的 .env 仍留著未帶前綴的變數名，這是已知缺口。
    # 判定為 ask 而非 deny 是刻意的：擋死會讓舊專案與臨時 debug 無法使用，
    # 而摩擦力會讓人乾脆關掉整套護欄——那才是真正的失敗模式。
    if tool == "Bash" and not DEV_TOKEN.search(text):
        legacy = unprefixed_db_vars(text)
        if DB_TOUCH.search(text) or legacy:
            detail = f"偵測到未帶前綴的連線變數：{', '.join(sorted(set(legacy)))}\n" if legacy else ""
            ask(
                "這條指令會碰到資料庫，但沒有出現任何 DEV_ 前綴的環境變數。\n"
                f"{detail}"
                "它連到哪裡完全取決於環境中既有的變數值，本守衛無法判斷。\n"
                "請確認目標是開發環境後再放行。"
            )

    allow()


if __name__ == "__main__":
    main()
