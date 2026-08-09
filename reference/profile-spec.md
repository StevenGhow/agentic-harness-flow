# Profile 元規格

**這份文件的目的：讓 LLM 面對任何新專案，都能自己推導出正確的專案規則，而不需要有人事先窮舉專案類型。**

引擎（`engine.md`）是不變的骨架。Profile 是每個 repo 的變數。這份元規格定義「profile 必須填哪些欄位」以及「怎麼推導出這些欄位」。

---

## 推導原則

- **能從環境查到的，一律自己查，不要問人。** 語言、框架、測試工具、CI 設定、依賴圖、既有 schema、既有命名慣例，全部靠探索 codebase 取得。
- **只把真正需要人類決策的拿出來問。** 判準：這個答案是否無法從 codebase 觀察得知，且答錯的後果由人承擔。
- **一次問一題，附上你的推薦答案與理由。**

---

## 七個推導問題

每個問題對應 profile 的一個區塊。

### Q1 — 產出被誰消費？
選項：人直接看 / 其他程式 import / 下游 pipeline 讀取 / 外部系統呼叫

→ 產生 **`contract_strictness`**：破壞性改動政策、是否需要 deprecation 週期、是否需要 changelog 與版本號、是否需要在改動前 grep 所有呼叫點。

### Q2 — 做錯的後果是什麼？
選項：數字算錯 / 服務中斷 / 資料遺失或重複 / 法遵或授權風險 / 只影響自己

→ 產生 **`tripwires`**：高風險動作清單與優先序。後果越不可逆，越該列入必停。

### Q3 — 「對」的可驗證定義是什麼？
可能的形式：單元測試 / golden dataset 比對 / 冪等重跑一致 / 合成故障注入 / schema 契約檢查 / 效能結構指標

→ 產生 **`verification`**：客觀閘門的具體指令與通過條件。

### Q4 — 哪些動作不可逆？
例如：DDL、prod 寫入、對外發送、版本發布、刪除資料

→ 產生 **`hard_gates`** 的補充位置（引擎已有 Gate 1 / Gate 2，此處決定是否需要額外的第三個 gate）。

### Q5 — 這個領域最常見的失敗模式是什麼？
→ 產生 **`rubric`**：reviewer 的專案層檢查表。**這一項決定 review 的品質**，值得花最多心力。

推導方式：讀既有的 bug 修正 commit、既有測試在測什麼、既有 code review 留言、README 的 caveat 段落。

### Q6 — 改動的爆炸半徑怎麼量？
例如：誰 import 這個模組、誰讀這張表、哪些 dashboard 依賴這個指標

→ 產生 **`blast_radius_cmd`**：Plan 階段要執行的具體影響面分析指令。

### Q7 — 除了程式碼還要交什麼？
例如：docstring、CHANGELOG、欄位 comment、儀表板、告警規則、範例 notebook

→ 產生 **`dod`**：Definition of Done 清單。

### Q8 — 怎麼確認「現在連的是測試環境」？
**只有這個專案答得出來，因為連線封裝在專案自己的套件裡。**

→ 產生 **`preflight`**：一條在目標 process 內部執行的指令，回報真實連線狀態。

引擎規定契約，你填實作：

```
<preflight_cmd>  →  stdout JSON
{"host": "...", "database": "...", "agent_env": "test|prod|absent", "unprefixed_db_vars": ["..."]}
```

| 欄位 | 意義 |
|---|---|
| `host` / `database` | **實際**連上的目標，不是設定檔上寫的 |
| `agent_env` | 庫內標記表 `_agent_env` 的 `env` 值；查不到填 `absent` |
| `unprefixed_db_vars` | 環境中未帶 `DEV_`/`PROD_` 前綴的 DB 連線變數名（舊名殘留偵測） |

推導方式：找出專案怎麼建立連線（內部套件？`clickhouse-connect`？`pymysql`？），寫一支最小 script 呼叫同一條路徑，把它實際連到的位置印出來。**不要重新實作連線邏輯**——那會驗到一條 agent 實際上不走的路，等於沒驗。

同時要確認專案已具備**映射層**：讀 `DEV_*` 前綴的環境變數，明確傳進既有連線套件。若尚未存在，`init-profile` 產出骨架，**由人填寫並列入凍結清單**——裡面那個合法的 `PROD_` 字串是 agent 永遠不得寫入的東西。

---

## Profile 檔案結構

推導完成後，寫入 `.agent/profile.md`，結構如下：

```yaml
---
profile_version: 1
mode: build            # build | patrol
contract_strictness: strict | moderate | loose
---

## verification
objective_gates:
  - name: tests
    cmd: "uv run pytest -q --tb=short"
    must_pass: true
  - name: types
    cmd: "uv run mypy src/"
    must_pass: true
  - name: lint
    cmd: "uv run ruff check ."
    must_pass: true
  - name: duplication
    cmd: "uv run pylint --enable=duplicate-code --min-similarity-lines=8 src/"
    must_pass: false          # 只產生候選清單
fixtures_path: tests/fixtures/
perf_thresholds:
  clickhouse_scan_amplification_max: 100
  mysql_explain_type_forbidden: [ALL]

## preflight
cmd: "uv run python -m mypkg._env --report"
env_mapping_path: src/mypkg/_env.py      # 凍結。含唯一合法的 PROD_ 字串

## tripwires
- pattern: "CREATE TABLE|ALTER TABLE|DROP|TRUNCATE"
  reason: DDL 不可逆
- pattern: "symbol.*map|instrument.*reconcil"
  reason: 跨來源識別碼對應需人工審
- max_files_changed: 15

## rubric
- id: R1
  severity_hint: Blocker
  check: SQL 是否使用字串拼接而非參數化
- id: R2
  severity_hint: Major
  check: 大結果集是否未分塊，可能 OOM
# ...

## blast_radius
- cmd: "rg -n 'from mypkg.ticks import' --glob '!tests/**'"
  meaning: 找出所有呼叫點

## dod
- 每個新公開函式有 docstring 且 doctest 可執行
- 每個新資料表欄位有非空 comment
- CHANGELOG 有對應條目
```

---

## 演化機制

- 每次 run 的 Summary 階段，若發生「review 沒抓到但後來出問題」或「tripwire 誤報 / 漏報」，寫一條增修提案到 `.agent/profile-proposals.md`
- **不得自動修改 `profile.md`**
- 由人定期批次審核合併

**為什麼要人工節流**：自動演化的規則系統會漂移。每踩一次坑就加一條規則，半年後 rubric 有 200 條，reviewer 反而失焦。

**同時記錄 rubric 命中率**：哪條抓到過真問題、哪條從沒命中。從未命中的條目是刪除候選。
