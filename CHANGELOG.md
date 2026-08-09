# Changelog

## 0.2.0 — 2026-08-09

資料庫安全模型重做。起因是實測發現 `guard_sql.py` 對主要的資料庫存取路徑
（Python client + 內部封裝套件）**完全看不見**——它在 `looks_like_sql` 就提早
放行，而文件卻宣稱它是擋在 prod 前面的機制。

- **新增 `DEV_`/`PROD_` 環境變數命名慣例**（引擎寫死）。判別軸從「database
  名稱長什麼樣」（執行期不可見，只能猜）換成「原始碼裡有沒有 `PROD_`」
  （詞彙層可見，grep 得到、hook 攔得到）
- **新增 `guard_env.py`**，掛在 Bash 與 Edit/Write 兩處。執行點從
  `PreToolUse(Bash)`（看不見 Python）上移到 `PreToolUse(Edit|Write)`
  （agent 寫的每一行都必經）。三級規則：`PROD_`/prod flag → deny 無例外；
  碰 DB 但無 `DEV_` → ask；帶 `DEV_` → allow
- **新增 `read_event_strict()`**（fail-closed）。絕對規則不能建在 `read_event()`
  的 fail-open 地基上——一個畸形事件等於一次無聲放行
- **profile 元規格新增 Q8**：`preflight` 契約。在目標 process 內部執行、回報
  真實連上的 host 與 database，這是唯一能穿透 Python 封裝的位置。取代原本
  「agent 必須自己去查 `_agent_env`」那段 prompt 叮嚀
- **rubric 新增 C7**：環境變數名須為字面字串（動態拼接會讓詞彙層檢查失效）、
  未帶前綴的舊名變數、寫死的連線目標
- **`guard_sql.py` 降級**為 CLI 誤操作守衛，並修三個實測出的缺陷：
  `--database` 分支因正則結尾多一個 `\.` 而是死碼；檔案／pipe／heredoc 餵入的
  SQL 完全放行；`mysqlimport` 不在 client 清單內
- **文件誠實化**：README 與 engine.md 明寫第一層防線是憑證範圍而非本 plugin，
  並列出已知繞過路徑（client config 檔）與不涵蓋範圍（merged 後的 CI 執行）
- `test_db_marker_pattern` 由 required 降為選用，並註明僅為輔助

## 0.1.0 — 2026-08-04

初版。

- 引擎：9 階段迴圈、2 硬 gate + 條件式 tripwire、分級 severity 終止條件
- Profile 元規格：7 個推導問題，可為任意新專案型別生成規則
- 4 個 subagent：explorer / reviewer（唯讀）/ implementer（worktree 隔離）/ tracker-sync
- 6 個 hook：SessionStart 注入、SQL 守衛、凍結檔案守衛、流程圖重繪、Stop 交棒檢查、所有權驗證
- 自足式 HTML 流程圖，零外部依賴
- 一步安裝腳本，含 --dry-run 與 --uninstall
