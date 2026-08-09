# Changelog

## 0.1.0 — 2026-08-04

初版。

- 引擎：9 階段迴圈、2 硬 gate + 條件式 tripwire、分級 severity 終止條件
- Profile 元規格：7 個推導問題，可為任意新專案型別生成規則
- 4 個 subagent：explorer / reviewer（唯讀）/ implementer（worktree 隔離）/ tracker-sync
- 6 個 hook：SessionStart 注入、SQL 守衛、凍結檔案守衛、流程圖重繪、Stop 交棒檢查、所有權驗證
- 自足式 HTML 流程圖，零外部依賴
- 一步安裝腳本，含 --dry-run 與 --uninstall
