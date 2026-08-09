---
name: resume
description: 接手一個中斷的 AgentLoop run。當先前的 session 意外結束、context 耗盡、或使用者要繼續之前的任務時使用。
---

# 續跑一個 run

Run ID：$ARGUMENTS（未提供則列出 `.agent/runs/` 下所有未完成的 run 讓使用者選）

## 接手協定 — 依此順序讀，不得跳過

1. `.agent/runs/<run_id>/state.json` — 目前階段、迭代次數、gate 狀態、spec 是否凍結
2. `.agent/specs/<run_id>.md` — 驗收標準（權威來源，不要依賴記憶）
3. `.agent/runs/<run_id>/decisions.md` — **特別注意「已排除的方案」段落**，避免重踩
4. `.agent/runs/<run_id>/plan.md` — 找出第一個未完成的 work_item
5. `.agent/profile.md` — 專案規則
6. `${CLAUDE_PLUGIN_ROOT}/reference/engine.md` — 迴圈骨架

## 接手後的第一個動作

向使用者摘要三件事，再繼續：
- 目前停在哪個階段、為什麼停
- 下一個要做的 work_item 是什麼
- 有沒有未解決的 gate 或升級事項

若 `state.json` 顯示停在 Gate 1 或 Gate 2，**不要自行繼續**，先取得核可。
