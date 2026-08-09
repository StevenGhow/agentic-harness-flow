---
name: init-profile
description: 為目前的 repo 推導並產生 AgentLoop 專案規則檔（.agent/profile.md）。當 repo 尚無 profile、或需要重新推導專案規則時使用。
---

# 產生專案 Profile

## 必讀
- `${CLAUDE_PLUGIN_ROOT}/reference/profile-spec.md` — 八個推導問題與 profile 結構

## 程序

### 第一步：自行探索，不要問人
從 codebase 取得以下事實。**能查到的一律不問**：
- 語言、套件管理工具（`pyproject.toml` / `package.json` / `uv.lock`）
- 測試框架與實際可執行的指令
- lint / type check 設定（`ruff.toml`、`mypy.ini`、`pyproject.toml` 的對應區塊）
- CI 設定檔中已在跑什麼
- 既有的資料庫連線方式、schema 定義位置
- 既有 fixture 或測試資料的位置與格式
- 近期 bug 修正 commit 在修什麼（這是 rubric 最好的來源）
- README 裡的 caveat 與已知限制

把探索工作交給 `explorer` subagent，避免污染主 context。

### 第二步：逐題確認，一次一題
針對八個推導問題中**無法從 codebase 判定**的部分，逐一詢問使用者。
每題附上你的推薦答案與理由。**不要一次問多題。**

### 第三步：環境變數映射層（僅當專案會連資料庫）

檢查專案是否已有讀取 `DEV_*` 前綴環境變數的映射層。若無，**產出骨架但不要填完**：

```python
# src/<pkg>/_env.py —— 由人填寫，填完列入凍結清單
import os

# agent 不得寫入這個檔案。裡面那個 PROD_ 字串是整個 repo 唯一合法的一處，
# 而 guard_env.py 會拒絕 agent 寫出 PROD_，包括在這裡。
def connection_params(prod: bool = False):
    prefix = "PROD_" if prod else "DEV_"     # ← 由人補上
    return {
        "host": os.environ[prefix + "CLICKHOUSE_HOST"],   # ← 由人改成字面字串形式
        ...
    }
```

**注意骨架裡刻意留了兩個違規示範**（動態拼接 `prefix + "..."`、以及 `PROD_` 字串）。
這正是要交給人處理的原因：agent 寫不出來也不該寫。請向使用者說明：

1. 這個檔案由他親手完成
2. 完成後路徑寫進 profile 的 `preflight.env_mapping_path`
3. 該路徑列入凍結清單，之後 agent 不得修改
4. 檔案內的環境變數名要改成字面字串（`os.environ["DEV_CLICKHOUSE_HOST"]`），
   動態拼接會讓詞彙層守衛失效

接著與使用者確認 `preflight.cmd`：一支在**目標 process 內部**執行、回報真實連線的指令。
不要重新實作連線邏輯——那會驗到一條 agent 實際上不走的路。

### 第四步：產出
- 寫 `.agent/profile.md`（結構見 profile-spec.md）
- 寫 `.agent/config.yml`：`profile_version`、`default_epic`、`capabilities`（探測到的可用工具）
- 建立 `.agent/specs/`、`.agent/runs/`
- 寫 `.gitignore` 條目：`.agent/runs/`
- 若 repo 有 gitignore 的檔案是每個 worktree 都需要的（`.env`、`.venv`），建立 `.worktreeinclude`

### 🚦 Gate 0
把產出的 profile 呈現給使用者核可。**核可後才提交進版控。**
