# AgentLoop 引擎規格

這份文件是迴圈的骨架，所有專案共用。**專案特有的規則一律來自 `.agent/profile.md`，不寫在這裡。**

---

## 0. 三條不可違反的原則

1. **狀態在磁碟，不在 context。** 每個階段結束、每次 gate 前、每次升級前，必須先寫 `state.json` 再繼續。Context 壓縮沒有預警，寫檔晚了就是失去進度。
2. **驗收標準預設為 FAIL。** 每條 AC 的初始狀態是 `false`，只有在 `evidence` 欄位填入可查證的證據（測試名稱、查詢輸出、檔案位置）後才能翻成 `true`。**沒有證據就不能宣告通過。**
3. **護欄是機制，不是叮嚀。** 凡是需要靠 prompt 拜託 agent 自我克制的規則，長時間跑下來一定會失守。所有硬性限制都由 hook 執行。

---

## 1. 兩種模式

| 模式 | 觸發 | 權限 | 用途 |
|---|---|---|---|
| `build` | 人工 `/agentloop:run` | 可讀寫程式碼 | 新功能、重構、修 bug |
| `patrol` | 排程（launchd/cron）呼叫 `claude -p` | **唯讀**，只能寫 `.agent/` 與開票 | 巡邏偵測：新資料、延遲異常、網站改版 |

`patrol` 模式**永遠不得修改程式碼**。發現問題就開票，由人決定是否啟動 `build`。

---

## 2. 階段流程

| # | 階段 | 主要產出 | 執行者 |
|---|---|---|---|
| 0 | Intake | 讀取任務描述、既有票、profile | 主 session |
| 1 | **AC 定稿** | `specs/<KEY>.md` | 主 session（`explorer` 協助偵察） |
| — | **🚦 Gate 1（硬）** | 人工核可 AC + 計畫 + 平行切分 | 人 |
| 2 | Plan | `plan.md`（YAML work_items）、`plan.html` | 主 session |
| 3 | Implement | 程式碼 + 測試 | 主 session 或 `implementer` subagent |
| 4 | Self-verify | 客觀閘門全綠 | 主 session |
| 5 | Review | `review.md` | `reviewer` subagent（獨立 context） |
| 6 | Fix | 修正 commit | 主 session |
| 7 | Tracker 同步 | ticket key | `tracker-sync` subagent |
| 8 | Summary | `summary.md`、最終 `plan.html` | 主 session |
| — | **🚦 Gate 2（硬）** | 人工審 diff + review + summary | 人 |

> Gate 1 把 AC 與 Plan 合併成一次審查，避免打斷你兩次。Plan 階段實際在 Gate 1 前就跑完。

---

## 3. Gate 與 Tripwire

### 硬 Gate（每次必停）
- **Gate 1**：AC 與 work_items 切分定稿後。Agent 必須列出：理解到的需求、做出的假設、判定為 out-of-scope 的項目、平行切分方案、epic 候選。
- **Gate 2**：PR 開出前。

### Tripwire（條件式，命中才停）
Plan 階段結束時自我檢查，命中任一項即停下詢問：
- 任何 DDL（`CREATE` / `ALTER` / `DROP` / `TRUNCATE`）或 index 變更
- 動到多個下游共用的 schema 或 mart 層資料表
- 跨來源識別碼對應（symbol reconciliation）邏輯
- 新增第三方依賴
- 動到認證、憑證或連線設定
- 改動既有公開函式的簽名或回傳結構
- 預估改動檔案數超過 profile 設定的上限

### 升級（Escalation，失敗才停）
與 gate 不同，升級只在異常時觸發：
- review→fix 迭代超過 `max_fix_iterations`
- 連續兩次工具呼叫產生相同錯誤（鬼打牆最早訊號）
- 逾時或超出 token 預算
- 外部服務不可用

升級時寫入：**卡在哪、已嘗試過什麼、排除了什麼、需要什麼決策**。

---

## 4. 完成判定

### 第一層｜客觀閘門（機器判定，必須 100% 通過）
- 測試全綠，且**測試數量不得減少**、覆蓋率不得下降
- lint / formatter / type check 全過
- 新增的公開介面必須有對應測試
- 每條 AC 的 `evidence` 欄位非空

### 第二層｜Review findings 分級
| 等級 | 定義 | 處理 |
|---|---|---|
| **Blocker** | 正確性錯誤、資料遺失或重複、注入風險、prod 誤寫、AC 未滿足 | 必修，擋門 |
| **Major** | 效能陷阱、錯誤處理缺失、時區/精度問題、結構性效能指標未達標 | 必修，擋門 |
| **Minor** | 可讀性、缺文件、可安全消除的重複程式碼 | 不擋門，合併成一張 tech-debt 票 |
| **Nit** | 命名、註解、風格偏好 | 直接丟棄，不記錄 |

**無法對應到任何一條 AC 或 rubric 的 finding，自動降為 Nit。**

### 第三層｜不變量保護（由 hook 執行）
- `specs/<KEY>.md` 在 Gate 1 通過後列為凍結，改動需人工核可
- 刪除測試、加 `skip` / `xfail`、放寬既有 assertion 需人工核可
- `plan.md` 的 `owns` 欄位在 fan-out 後凍結

### 第四層｜資源護欄
- review→fix 迭代上限（預設 3）
- 單次 run 的 wall-clock 與 token 上限
- 相同錯誤連續兩次即停

---

## 5. 重複程式碼的自動修正規則

**必須全部滿足才可自動抽取：**
- 重複出現 ≥ 3 次
- 每段 ≥ 8 行實質邏輯（不含 import、log、空行）
- 全部落在同一模組內
- 抽取方式限定為 extract function，置於同檔或同模組的 `_helpers.py`

**禁止自動執行（降為 Major 建議或觸發 tripwire）：**
- 跨模組抽取到共用 library
- 新增 base class / abstract class / 繼承階層
- 引入 config-driven 泛型化
- 修改公開 API 簽名

**先由 linter 標出候選**（`pylint --enable=duplicate-code --min-similarity-lines=8` 或 `jscpd`），agent 只在候選清單上動手，不自由心證。

---

## 6. 平行執行

### 切分規則（機器推導，非 agent 自由判斷）
`plan.md` 的 `parallel_group` 由三個條件推導：
1. `depends_on` 構成的 DAG 中，同一層才可能同組
2. 同組內任兩項的 `owns` 路徑集合不得相交
3. `db_write: true` 的項目不與任何項目同組，除非各自宣告獨立 database

Gate 1 會機器驗證這三條，違反即擋下要求重新規劃。

### 執行方式
- 所有 `build` run 一律在 worktree 內執行（`--worktree` 或 `isolation: worktree`），單軌也一樣
- 平行時由主 session 依 `parallel_group` 同時派出多個 `implementer` subagent
- **共用介面必須在 fan-out 前由單軌 session 定案並凍結**，寫入 `specs/interfaces.md`

### 事後驗證
每個 worker 回報實際動到的檔案，與 `owns` 比對。超出宣告範圍即為規劃錯誤，該項結果進入人工審查而非自動合併。

---

## 7. 資料庫存取

### 正確性驗證
一律使用本地小檔案 fixture（parquet / CSV），不使用 testcontainers。

### 環境變數命名慣例（引擎寫死，不可由 profile 覆寫）

連線參數一律以 `DEV_` 或 `PROD_` 為前綴：`DEV_MYSQL_USERNAME`、`PROD_CLICKHOUSE_HOST`。

專案提供**映射層**：讀 `DEV_*`，再明確傳進既有的連線套件。引擎不需要知道任何專案的變數名，公司既有的 CI 變數與內部套件都不必改動。

**為什麼是這條軸**：「連到哪一台」是執行期性質，命令字串裡沒有這個資訊，所以 Bash 層的正則結構上就看不穿 `uv run python etl/load.py`。前綴把它換成詞彙層可見的性質——diff 裡有沒有 `PROD_`。詞彙層 grep 得到、hook 攔得到，執行點也因此從 `PreToolUse(Bash)` 上移到 `PreToolUse(Edit|Write)`，agent 寫的每一行都必經。

| 情況 | 判定 | 理由 |
|---|---|---|
| 輸出含 `PROD_` 或 prod flag | **deny**，無例外 | 罕見且必然刻意。絕對規則不會腐爛 |
| 碰 DB 但未帶 `DEV_` | **ask** | 舊專案與 debug 的常態，擋死等於不能用 |
| 帶 `DEV_` | allow | |

配套約束：

- 環境變數名**必須是字面字串**。禁止 `os.environ[prefix + "MYSQL_USERNAME"]` 或 f-string 組名——動態拼接會讓詞彙層檢查失效
- 映射層裡那個合法的 `PROD_` 由**人寫一次**，寫完列入凍結清單。agent 永不寫 `PROD_`，無例外路徑
- 連線資訊只能來自環境變數，禁止寫死在任何檔案
- Prod 寫入永久禁止，無解鎖選項

### 寫入前的 preflight（由 profile 定義實作）

引擎只規定契約，實作由每個專案自己填（見 `profile-spec.md` Q8）：

```
<preflight_cmd>  →  stdout JSON
{"host": "...", "database": "...", "agent_env": "test|prod|absent", "unprefixed_db_vars": ["..."]}
```

- 在**目標 process 內部**執行，所以能穿透 Python 封裝——這是唯一看得到真實連線的位置
- 結果寫入 `.agent/runs/<id>/preflight.json`
- `agent_env != "test"` → 拒絕寫入並停下詢問
- `unprefixed_db_vars` 非空 → `ask`（舊名變數仍可用，但要你知道）

此前的版本把這段寫成「agent 必須自己去查 `_agent_env` 標記表」，那是 prompt 叮嚀，正是 §0.3 宣告絕不依賴的東西。現在它是機制。

### 安全模型的分層（務必理解）

**第一層是憑證範圍**：開發環境的 `.env` 不提供 prod 寫入帳密。這條組織層約定才是真正擋在 prod 前面的東西。

**第二層才是本引擎**：詞彙層規則 + preflight + `guard_sql.py`。用來擋誤操作，不是擋沒有它就會發生的災難。

`guard_sql.py` 只擋 CLI 誤操作，對 Python client 路徑結構上看不見。已知繞過路徑：client config 檔（`~/.my.cnf`、`~/.clickhouse-client/config.xml`）可直接提供 host 與密碼，既不經環境變數也不含 `PROD_`，只有 preflight 抓得到。merged 之後在 CI 的執行不在守備範圍。

### 寫入後強制效能檢測
**結構性指標擋門，絕對時間只做記錄。** 小資料上的絕對時間無法外推到 prod，會給出虛假的安全感。

ClickHouse：
- 掃描放大率 `read_rows / result_rows`（自 `system.query_log`）
- `EXPLAIN indexes = 1` 確認 partition pruning 與 primary key 篩選生效
- `read_bytes`、`memory_usage`
- 寫入後 `system.parts` 的 parts 數量與 merge 狀態
- 查詢 predicate 是否與 `ORDER BY` key 對齊
- 是否誤用 `FINAL`

MySQL：
- `EXPLAIN` 的 `type` 不得為 `ALL`
- `rows_examined / rows_sent` 比值
- 有無 `Using filesort` / `Using temporary`

具體門檻值由 `profile.md` 定義。

### 資料表文件
任何建表或寫入後，反查 `system.columns`（ClickHouse）或 `information_schema.COLUMNS`（MySQL），**斷言目標表每個欄位的 comment 皆非空**。不通過即 Blocker。

Comment 內容需包含：語意、單位、時區、值域或列舉、null 的意義、資料來源。

---

## 8. Session 與 context 管理

- **階段為界開新 session**；實作階段再依 work_item 細分，一個 work_item 一個 session
- **SessionStart hook 注入必讀清單**（上限 10,000 字元，故只注入指標與精簡狀態，全文由 agent 自行讀檔）
- **Stop hook 驗證落檔**：`state.json` 與 `decisions.md` 未更新即擋下要求補寫
- `decisions.md` **必須記錄否定結論**（試過什麼、為什麼不行），這是續跑時最容易丟失也最昂貴的資訊
- 若單一 work_item 大到會撐爆 context，代表 plan 拆得不夠細，回頭修 plan
- 測試輸出只保留失敗部分（`pytest -q --tb=short`），這是實作階段最大的 token 消耗源

---

## 9. Tracker（JIRA / GitHub Issues / 檔案）同步

| 類型 | 時機 | 數量 |
|---|---|---|
| Story / Task | Gate 1 通過後 | 每 run 一張，AC 全文貼進 description |
| Bug | patrol 偵測到異常，或 build 發現既有缺陷 | 每個獨立問題一張 |
| Tech-debt | Summary 階段，合併所有 Minor findings | 每 run 最多一張 |

**Epic 判定優先序**：指令明示 → `.agent/config.yml` 的 `default_epic` → 提議 top 3 候選讓你選（併入 Gate 1）→ 掛 `INBOX` 並加 `needs-triage`。

**冪等保護**：description 埋入 `<!-- agentloop-run:<run_id> hash:<sha> -->`；開票前先查同 hash 是否存在，存在則改為更新。

**絕對禁止自動執行**：關票、改狀態為 Done、指派給他人、改優先級、改 sprint、刪票、改他人開的票。

---

## 10. 狀態外顯

引擎保證產生兩份檔案，與任何外部工具無關：
- `.agent/runs/<id>/events.jsonl` — 機器讀，每個事件一行
- `.agent/STATUS.md` — 人讀，所有 run 的當前狀態與待辦

`notify_cmd` 為**可選** adapter，未設定即 no-op：
```
<notify_cmd> --level=blocked|escalated|done --run=<id> --title=<t> --body=<b>
```

通知分三級：🔴 需決策（gate、tripwire）、🟠 升級（失敗）、🟢 完成。前兩級立即發送，🟢 批次合併。
