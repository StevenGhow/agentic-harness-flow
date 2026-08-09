"""AgentLoop hook 共用工具。"""
import json
import os
import sys
from pathlib import Path


def read_event():
    """從 stdin 讀取 hook 事件 JSON。失敗時回傳空 dict，讓 hook 安全地無作用。"""
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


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
