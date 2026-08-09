#!/usr/bin/env bash
# 通知 adapter。未設定 notify_cmd 即為 no-op —— 引擎不依賴任何外部通知工具。
#
# 呼叫契約：
#   notify.sh --level=blocked|escalated|done --run=<id> --title=<t> --body=<b>
# 你的 notify_cmd 會收到完全相同的參數，可自行接 Telegram、Slack、email、
# macOS 通知，或什麼都不接。
set -euo pipefail
CMD="${CLAUDE_PLUGIN_OPTION_NOTIFY_CMD:-}"
[ -z "$CMD" ] && exit 0
exec "$CMD" "$@"
