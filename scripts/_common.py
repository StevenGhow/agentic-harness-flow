"""AgentLoop hook 共用工具。"""
import json
import os
import sys
from pathlib import Path


def read_event():
    """從 stdin 讀取 hook 事件 JSON。失敗時回傳空 dict，讓 hook 安全地無作用。

    刻意 fail-open：解析異常不該讓整個 session 卡死。絕對規則請改用
    read_event_strict()。
    """
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def read_event_strict(rule: str) -> dict:
    """fail-closed 版本，給不容許無聲放行的規則使用。

    read_event() 的 fail-open 對「DDL 要確認」這類建議性檢查是對的取捨，
    但對絕對禁令（例如 PROD_）就是漏洞：一個畸形事件等於一次無聲放行，
    而且不會留下任何痕跡。這裡寧可擋錯也不放過，並把原因講清楚讓人能排除。
    """
    try:
        raw = sys.stdin.read()
    except Exception as exc:
        deny(f"{rule}：無法讀取 hook 事件（{exc}）。此規則為 fail-closed，故拒絕。")
    if not raw.strip():
        deny(f"{rule}：hook 事件為空。此規則為 fail-closed，故拒絕。")
    try:
        return json.loads(raw)
    except Exception as exc:
        deny(f"{rule}：hook 事件非合法 JSON（{exc}）。此規則為 fail-closed，故拒絕。")


def project_dir(event):
    return Path(event.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def agent_dir(event):
    return project_dir(event) / ".agent"


def active_run(event):
    """找出目前進行中的 run 目錄。以 state.json 的 mtime 最新者為準。"""
    runs = agent_dir(event) / "runs"
    if not runs.is_dir():
        return None
    candidates = [p for p in runs.iterdir() if (p / "state.json").is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: (p / "state.json").stat().st_mtime)


def load_state(run_path):
    try:
        return json.loads((run_path / "state.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def emit_json(payload):
    """exit 0 + JSON。注意：JSON 與 exit 2 不可混用。"""
    sys.stdout.write(json.dumps(payload, ensure_ascii=False))
    sys.exit(0)


def allow():
    sys.exit(0)


def deny(reason):
    """PreToolUse 專用：以結構化 JSON 拒絕，理由會回饋給模型。"""
    emit_json({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    })


def ask(reason):
    """交由使用者裁決。"""
    emit_json({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    })


def append_event(run_path, level, message, **extra):
    if run_path is None:
        return
    import datetime
    rec = {
        "ts": datetime.datetime.now().astimezone().isoformat(),
        "level": level,
        "message": message,
    }
    rec.update(extra)
    try:
        with open(run_path / "events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass
