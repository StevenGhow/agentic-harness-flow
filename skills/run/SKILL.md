---
name: run
description: 啟動一次 AgentLoop 開發迴圈。當使用者要新增功能、重構、修 bug，並希望走「AC 定稿 → 計畫 → 實作 → 獨立審查 → 修正 → 開票 → 結案」的完整流程時使用。
disable-model-invocation: false
---

# AgentLoop — 執行一次開發迴圈

任務描述：$ARGUMENTS

## 開始前必讀

依序讀取，缺一不可：
1. `${CLAUDE_PLUGIN_ROOT}/reference/engine.md` — 迴圈骨架、gate、終止條件
2. `.agent/profile.md` — 本專案規則。**若不存在，先執行 `/agentloop:init-profile` 並停止**
3. `${CLAUDE_PLUGIN_ROOT}/reference/rubric-core.md` — 通用 review 檢查表

## 執行程序

### 階段 0 — Intake
- 產生 `run_id`：`<YYYY-MM-DD>-<slug>`
- 建立 `.agent/runs/<run_id>/`，寫入初始 `state.json`（模板見 `${CLAUDE_PLUGIN_ROOT}/templates/state.json`）
- 確認目前在 worktree 內。若否，提示使用者以 `claude --worktree <run_id>` 重新啟動

### 階段 1 — AC 定稿
- 派出 `explorer` subagent 偵察 codebase：既有實作、命名慣例、相關測試、可能的呼叫點
- 依 profile 的 `contract_strictness` 決定嚴格度
- 寫 `.agent/specs/<run_id>.md`，格式見 `${CLAUDE_PLUGIN_ROOT}/templates/spec.md`
- **每條 AC 的 `passed` 一律初始為 `false`，`evidence` 留空**

### 階段 2 — Plan
- 拆解為 work_items，格式見 `${CLAUDE_PLUGIN_ROOT}/templates/plan.md`
- 每項必填 `owns`（預測會動到的檔案路徑）、`depends_on`、`db_write`、`done_when`
- 執行 profile 的 `blast_radius` 指令，把影響面寫入 plan
- 依 `engine.md` 第 6 節推導 `parallel_group`
- 自我檢查 profile 的 `tripwires`，命中則標記
- 執行 `agentloop-render` 產生 `plan.html`

### 🚦 Gate 1
向使用者呈現，然後**停下等待**：
- AC 摘要與你做的假設、判定 out-of-scope 的項目
- work_items 與平行切分方案
- tripwire 命中清單（若有）
- Epic 候選 top 3（若 `tracker_default_epic` 未設定）
- `plan.html` 路徑

未取得明確核可**不得進入階段 3**。核可後把 spec 標記為凍結（`state.json` 的 `spec_frozen: true`）。

### 階段 3 — Implement
- 循序：主 session 逐一處理 work_item，每個 work_item 一個 session 邊界
- 平行：對同一 `parallel_group` 派出多個 `implementer` subagent（`isolation: worktree`）
- 共用介面必須先由單軌定案並寫入 `.agent/specs/interfaces.md` 後才可 fan-out

### 階段 4 — Self-verify
- 依序執行 profile 的 `objective_gates`
- 涉及 DB 寫入者，執行守衛斷言 → 寫入 → 效能結構指標檢測 → 欄位 comment 檢查
- 全綠才進入階段 5

### 階段 5 — Review
派出 `reviewer` subagent。**只給三樣輸入**：
1. `.agent/specs/<run_id>.md`
2. `git diff`（本次 run 的完整變更）
3. profile 的 `rubric` 區塊 + `rubric-core.md`

**不得提供**：你的實作討論、`plan.md`、先前輪次的 review 記錄。理由見 `engine.md`。

### 階段 6 — Fix
- 只修 Blocker 與 Major
- Minor 收集起來，Nit 丟棄
- 修完回到階段 4 重跑客觀閘門，再回階段 5 重審
- 超過 `max_fix_iterations` 即升級停止

### 階段 7 — Tracker 同步
派出 `tracker-sync` subagent，依 `engine.md` 第 9 節規則開票。

### 階段 8 — Summary
- 寫 `summary.md`：做了什麼、AC 逐條對照與證據、review 結論、開了哪些票、已知限制
- 寫 `profile-proposals.md`（若有規則增修建議）
- 重新產生最終 `plan.html`（移除自動重整）

### 🚦 Gate 2
呈現 diff 摘要、review 報告、summary、ticket keys，停下等待使用者決定是否開 PR。

## 貫穿全程的紀律

- **每個階段結束立刻寫 `state.json` 與 `events.jsonl`**，不要等
- 有否定結論就寫進 `decisions.md`：試過什麼、為什麼不行
- 連續兩次相同錯誤即停止並升級
- 絕不修改凍結的 spec、絕不刪除或放寬測試
