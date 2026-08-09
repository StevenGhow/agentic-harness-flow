# AgentLoop

驗收標準驅動的長時開發迴圈，打包成 Claude Code plugin。

```
AC 定稿 → 🚦Gate 1 → 計畫 → 實作 → 客觀閘門 → 獨立審查 → 修正 → 開票 → 摘要 → 🚦Gate 2
```

## 安裝

```bash
git clone <your-repo> agentloop && cd agentloop
./install.sh
```

重啟 Claude Code 即可使用。`./install.sh --dry-run` 先看它會做什麼，`--uninstall` 移除。

安裝目標是 `~/.claude/skills/agentloop/`。任何位於 skills 目錄下、含有 `.claude-plugin/plugin.json` 的資料夾，會自動以 `agentloop@skills-dir` 載入——不需要 marketplace、沒有額外安裝步驟。這就是一步到位的來源。

## 指令

| 指令 | 用途 |
|---|---|
| `/agentloop:init-profile` | 為 repo 推導專案規則。新 repo 的第一步 |
| `/agentloop:run <任務>` | 啟動一次完整迴圈 |
| `/agentloop:resume <run-id>` | 接手中斷的 run |
| `/agentloop:status` | 所有 run 的狀態總覽 |

建議在 worktree 中執行：`claude --worktree <任務名>`

## 四層架構

| 層 | 內容 | 誰寫 | 變動頻率 |
|---|---|---|---|
| **Engine** | 階段、gate、終止條件、防作弊、資源護欄 | 固定 | 幾乎不變 |
| **Profile 元規格** | 七個推導問題，讓 LLM 為**任何**新專案生出規則 | 固定 | 半年一次 |
| **Instance Profile** | 某個 repo 的實際規則 | LLM 推導、你核可 | 每個新專案一次 |
| **Run State** | 單次任務進度 | Agent 自動 | 每次任務 |

價值在第二層：與其窮舉專案類型（永遠會有下一種），不如寫一份推導法則。

## 檔案佈局

```
<repo>/.agent/
├── profile.md              # 進版控。專案規則
├── config.yml              # 進版控。epic、capabilities
├── specs/<run_id>.md       # 進版控。驗收標準，Gate 1 後凍結
├── STATUS.md               # 所有 run 的總覽
└── runs/<run_id>/          # gitignore
    ├── state.json          # 機器讀：階段、迭代、gate 狀態
    ├── plan.json           # 機器讀：work_items（單一真實來源）
    ├── plan.html           # 人讀：流程圖 + 狀態疊加
    ├── plan.mmd            # mermaid，GitHub/Obsidian 可直接渲染
    ├── decisions.md        # 決策記錄，**含已排除的方案**
    ├── review.md
    └── events.jsonl
```

`specs/` 進版控是刻意的：驗收標準會出現在 PR diff 裡，你能一併審查「當初講好的標準有沒有被偷改」。

## 護欄（全部由 hook 執行，不靠 prompt 拜託）

| Hook | 作用 |
|---|---|
| `SessionStart` | 注入必讀清單與精簡狀態（上限 10,000 字元，故只給指標不給全文） |
| `PreToolUse(Bash + Edit)` | 環境變數守衛：`PROD_` 永久拒絕，缺 `DEV_` 需確認（見下節） |
| `PreToolUse(Bash)` | DDL 需人工確認；`SELECT *` 無 `LIMIT` 需確認 |
| `PreToolUse(Edit)` | 凍結的 spec 不可改；新增 skip/xfail、移除 assertion 需確認 |
| `PostToolUse(Edit)` | 自動重繪 `plan.html` |
| `Stop` | 交棒檢查：`state.json` 與 `decisions.md` 未更新即擋下要求補寫 |
| `SubagentStop` | 比對實際改動檔案與 `plan.json` 宣告的 `owns` |

## 資料庫安全模型

**第一層防線是憑證範圍，不是這個 plugin。** 開發環境的 `.env` 不提供正式環境的寫入帳密——這條組織層的約定才是真正擋在 prod 前面的東西。plugin 提供的是第二層，用來擋誤操作，不是用來擋沒有它就會發生的災難。這點務必理解，高估的保護比沒有保護更危險。

### 環境變數命名慣例（引擎寫死）

連線參數一律以 `DEV_` 或 `PROD_` 為前綴：

```
DEV_MYSQL_USERNAME       PROD_MYSQL_USERNAME
DEV_CLICKHOUSE_HOST      PROD_CLICKHOUSE_HOST
```

專案自己寫一層**映射層**，讀 `DEV_*` 再明確傳進既有的連線套件。引擎因此不需要知道任何專案的變數名，可攜性不受影響；公司既有的 CI 變數與內部套件都不必改。

**這個慣例的用途不是整齊。** 「我連到哪一台」原本是執行期才存在的性質，命令字串裡沒有這個資訊，所以 Bash 層的正則永遠猜不到——`uv run python etl/load.py` 看起來人畜無害。前綴把它換成**詞彙層可見**的性質：diff 裡有沒有出現 `PROD_`。而詞彙層的東西 grep 得到、hook 攔得到、reviewer 只拿 diff 也看得到。執行點因此從 `PreToolUse(Bash)`（看不見 Python）上移到 `PreToolUse(Edit|Write)`（agent 寫的每一行都必經）。

### 三級規則

| 情況 | 判定 | 理由 |
|---|---|---|
| 輸出含 `PROD_` 或 `--prod` | **deny**，無例外 | 罕見且必然刻意。絕對規則不會腐爛；「某些檔案可以」的規則半年後一定長出第二、第三個例外 |
| 碰 DB 但未帶 `DEV_` | **ask** | 舊專案與臨時 debug 的常態。擋死等於裝上第一天就不能用，而摩擦力會讓人乾脆關掉整套護欄 |
| 帶 `DEV_` | allow | |

映射層裡那個合法的 `PROD_` 字串**由人寫一次**，寫完列入凍結清單。agent 永遠不寫 `PROD_`，沒有例外路徑。

### 涵蓋範圍的誠實聲明

- **`guard_sql.py` 不是 prod 屏障。** 它擋 CLI 誤操作（DDL、無 LIMIT 的全表掃描），對 Python client 路徑結構上就看不見。真正的屏障是憑證範圍與上面的詞彙層規則
- **client config 檔繞過一切。** `~/.my.cnf`、`~/.clickhouse-client/config.xml` 可直接提供 host 與密碼，既不經環境變數也不含 `PROD_`。兩層都看不到，只有 preflight 能事後抓到
- **舊名變數是已知缺口。** `.env` 若仍留著 `CLICKHOUSE_HOST` 這類未帶前綴的名字，agent 用它完全合法。目前判定為 `ask` 而非 deny，就是為了讓舊專案裝得起來

## Subagents

| Agent | 隔離 | 角色 |
|---|---|---|
| `explorer` | 唯讀 | 大量搜尋讀檔，回傳 500 字摘要，保護主 context |
| `reviewer` | 唯讀 | **只收 AC + diff + rubric 三樣輸入** |
| `implementer` | `isolation: worktree` | 實作單一 work_item，不得越過 `owns` 邊界 |
| `tracker-sync` | — | 開票，隔離冗長的 API 回應 |

Reviewer 刻意**不給**實作討論與 plan。一旦它讀到「我之所以這樣寫是因為……」，就會接受那個前提而不是獨立判斷。**Review 的價值來自無知，不是資訊完整。**

## 流程圖

`plan.html` 是 `plan.json` 的決定性投影，由腳本生成，**不是 LLM 自由繪製**。若讓 agent 畫圖說明計畫，它畫的是它*描述*的計畫而非寫定的計畫，兩者會悄悄分岔——而你會在 Gate 1 核可一個實際上不同的計畫。

- 完全自足：無 CDN、無 npm 依賴、無網路請求，避開 `file://` 的 CORS 限制與供應鏈風險
- 進行中：`<meta refresh>` 每 5 秒自動重載，`sessionStorage` 還原捲動位置
- 結案時：移除 refresh，變成靜態報告

## 通知

引擎只保證兩份檔案：`events.jsonl`（機器）與 `STATUS.md`（人）。

`notify_cmd` 是**可選** adapter，未設定即 no-op：

```
<notify_cmd> --level=blocked|escalated|done --run=<id> --title=<t> --body=<b>
```

接 Telegram、Slack、email、macOS 通知或什麼都不接，引擎一行都不用改。**刻意不做雙向控制**：在手機上按 approve 會讓 gate 從安全機制退化成儀式，而且會開一條「外部訊息 → 觸發本機執行」的通道。

## 平行執行

`parallel_group` 由三個條件機械推導，不是 agent 的直覺判斷：

1. `depends_on` DAG 的同一層
2. 同組內任兩項的 `owns` 不得相交
3. `db_write: true` 不與任何項目同組

Gate 1 會驗證這三條。**共用介面必須在 fan-out 前定案並凍結**——語意衝突的根源是多個 worker 同時定義共用語彙，先凍結語彙就消滅了根源。worktree 隔離的是檔案，不是語意。

## 安全說明

- `install.sh` 純本機操作，不發送網路請求、不需要 sudo、不觸碰 `.env` 或任何憑證
- 覆寫前自動備份，`--dry-run` 可先預覽
- 全部是可讀的 shell、Python 與 markdown，請自行審閱
- **已知取捨**：hook 腳本在收到無法解析的事件時採取 fail-open（放行）。這是為了避免任何解析異常導致整個 session 卡死。若你的環境需要 fail-closed，修改 `scripts/_common.py` 的 `read_event()`。

## 已知限制

- **merged 之後的 CI 執行不在守備範圍。** agent 寫的 ETL code 被合併後會在 CI 裡用具備 prod 寫入帳密的環境執行。憑證範圍保護的是 agent *當下*那個 process，不是 agent *產出的程式碼*；hook 也不在 CI 裡。這段由 PR review 與 CI 權限負責，AgentLoop 不宣稱涵蓋
- `patrol` 模式需要外部排程（launchd / cron）呼叫 `claude -p`，plugin 本身不含排程器
- 平行 worker 若共用同一個測試資料庫會互相污染，破壞效能結構指標的量測。需為每個 worker 準備獨立 database 或表命名空間
- 每個 worktree 需要自己安裝依賴（`uv sync`）；gitignore 但每個 worktree 都需要的檔案請列進 repo 根目錄的 `.worktreeinclude`

## 設計來源

- Anthropic《Effective harnesses for long-running agents》：initializer/coding agent 分工、進度檔案、Default-FAIL 契約、fresh-context evaluator
- Anthropic `cwc-long-running-agents`：每條標準預設 false、評分者無 Write/Edit 工具
- Geoffrey Huntley 的 Ralph Wiggum loop：每次迭代乾淨 context、一次一個任務、進度累積在檔案與 git 而非 context
- GitHub Spec Kit：規格先行
