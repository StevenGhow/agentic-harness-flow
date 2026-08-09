---
name: status
description: 顯示所有 AgentLoop run 的狀態總覽。當使用者想知道有哪些任務在進行中、卡在哪裡時使用。
---

# Run 狀態總覽

1. 執行 `agentloop-status` 產生最新的 `.agent/STATUS.md`
2. 讀取並以表格呈現：run_id、階段、狀態（進行中 / 待 gate / 已升級 / 完成）、最後更新時間
3. 對於待 gate 或已升級的 run，附上一句話說明需要什麼決策
4. 附上各 run 的 `plan.html` 路徑

不要逐一展開細節，保持在一個畫面內可掃描。
