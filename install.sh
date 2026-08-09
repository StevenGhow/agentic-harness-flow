#!/usr/bin/env bash
# AgentLoop 一步安裝。
#
# 安全設計（刻意如此，請自行審閱本檔）：
#   - 純本機操作，全程不發送任何網路請求
#   - 不需要 sudo，不寫入系統目錄
#   - 冪等：重複執行不會壞掉
#   - 覆寫前自動備份為 <目錄>.bak.<timestamp>
#   - --dry-run 先印出所有將執行的動作
#   - 不讀取、不寫入、不傳送任何憑證或 .env
#
# 原理：安裝目標是 ~/.claude/skills/agentloop/。任何位於 skills 目錄下、
# 且含有 .claude-plugin/plugin.json 的資料夾，會在下次啟動時自動以
# agentloop@skills-dir 載入，不需要 marketplace、不需要額外的安裝步驟。
# 這就是「一步到位」的來源。

set -euo pipefail

PLUGIN_NAME="agentloop"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="${HOME}/.claude/skills/${PLUGIN_NAME}"
DRY_RUN=0
UNINSTALL=0

for arg in "$@"; do
  case "$arg" in
    --dry-run)   DRY_RUN=1 ;;
    --uninstall) UNINSTALL=1 ;;
    -h|--help)
      echo "用法: ./install.sh [--dry-run] [--uninstall]"
      exit 0 ;;
    *) echo "未知參數: $arg" >&2; exit 1 ;;
  esac
done

say()  { printf '  %s\n' "$*"; }
step() { printf '\n\033[1m%s\033[0m\n' "$*"; }
run()  { if [ "$DRY_RUN" -eq 1 ]; then say "[dry-run] $*"; else eval "$@"; fi; }

# ---------------------------------------------------------------- 解除安裝
if [ "$UNINSTALL" -eq 1 ]; then
  step "解除安裝 ${PLUGIN_NAME}"
  if [ -d "$DEST" ]; then
    run "rm -rf '$DEST'"
    say "已移除 $DEST"
    say "重啟 Claude Code 或執行 /reload-plugins 生效。"
  else
    say "未安裝，無需處理。"
  fi
  exit 0
fi

# ---------------------------------------------------------------- 環境前檢
step "環境檢查"
FATAL=0

if command -v claude >/dev/null 2>&1; then
  say "✓ claude $(claude --version 2>/dev/null | head -1)"
else
  say "✗ 找不到 claude CLI（必要）"; FATAL=1
fi

if command -v git >/dev/null 2>&1; then
  GV="$(git --version | awk '{print $3}')"
  if [ "$(printf '%s\n2.5.0\n' "$GV" | sort -V | head -1)" = "2.5.0" ]; then
    say "✓ git $GV（支援 worktree）"
  else
    say "✗ git $GV 過舊，worktree 需要 2.5 以上"; FATAL=1
  fi
else
  say "✗ 找不到 git（必要）"; FATAL=1
fi

if command -v python3 >/dev/null 2>&1; then
  say "✓ python3 $(python3 -c 'import sys;print(".".join(map(str,sys.version_info[:3])))')"
else
  say "✗ 找不到 python3（hook 腳本必要）"; FATAL=1
fi

for opt in jq uv rg; do
  if command -v "$opt" >/dev/null 2>&1; then say "✓ $opt"; else say "· $opt 未安裝（選用）"; fi
done

if [ "$FATAL" -eq 1 ]; then
  printf '\n必要條件未滿足，已中止。未對系統做任何變更。\n' >&2
  exit 1
fi

# ---------------------------------------------------------------- 安裝
step "安裝到 $DEST"

if [ -d "$DEST" ]; then
  BK="${DEST}.bak.$(date +%Y%m%d%H%M%S)"
  say "偵測到既有安裝，備份為 $(basename "$BK")"
  run "mv '$DEST' '$BK'"
fi

run "mkdir -p '$(dirname "$DEST")'"
run "mkdir -p '$DEST'"

for item in .claude-plugin skills agents hooks scripts reference templates bin README.md; do
  [ -e "${SRC}/${item}" ] || continue
  run "cp -R '${SRC}/${item}' '${DEST}/'"
  say "→ ${item}"
done

run "chmod +x '${DEST}'/scripts/*.py '${DEST}'/scripts/*.sh '${DEST}'/bin/* 2>/dev/null || true"

# ---------------------------------------------------------------- 驗證
step "驗證"
if [ "$DRY_RUN" -eq 1 ]; then
  say "[dry-run] 略過驗證"
else
  if claude plugin validate "$DEST" --strict 2>/dev/null; then
    say "✓ plugin 結構驗證通過"
  else
    say "· 驗證回報了警告，請執行以下指令查看細節："
    say "  claude plugin validate $DEST --strict"
  fi
fi

# ---------------------------------------------------------------- 完成
step "完成"
cat <<'MSG'
  重啟 Claude Code（或執行 /reload-plugins）後即可使用：

    /agentloop:init-profile     為目前 repo 推導專案規則（新 repo 的第一步）
    /agentloop:run <任務描述>    啟動一次完整開發迴圈
    /agentloop:resume <run-id>  接手中斷的 run
    /agentloop:status           所有 run 的狀態總覽

  建議在 worktree 中執行 build 任務：
    claude --worktree <任務名>

  首次使用時 Claude Code 會提示設定 userConfig（預設 epic、通知指令、
  測試庫名稱 pattern、修正迭代上限）。全部可留空使用預設值。

  解除安裝：./install.sh --uninstall
MSG
