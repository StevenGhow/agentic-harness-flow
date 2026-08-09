# 通用 Review 檢查表

所有專案共用。專案特有的檢查項來自 `.agent/profile.md` 的 `rubric` 區塊。

## C1 — AC 符合度（優先於一切）
- 每條 AC 是否真的被實作，而非部分實作後宣稱完成
- evidence 是否真的支持結論。測試存在 ≠ 測試有意義
- 是否有 AC 被靜默忽略

## C2 — 正確性
- 邊界條件：空輸入、單筆、極大量
- 空結果的處理是否與 AC 一致
- 錯誤處理：是否吞掉例外、是否回傳誤導性的預設值
- 並發與重入：共用狀態、非冪等操作

## C3 — 資料正確性
- 時區：naive / aware 混用、UTC 與本地時間邊界
- 數值精度：金額與價格是否誤用 float
- 去重與主鍵唯一性
- 部分寫入：失敗後資料是否處於半完成狀態

## C4 — 資源
- 大結果集是否未分塊而可能 OOM
- 連線 / 檔案 handle 是否洩漏
- 迴圈內的 I/O（N+1）

## C5 — 安全
- SQL 字串拼接
- 憑證、連線字串、token 是否出現在程式碼或 log
- 外部輸入是否驗證

## C7 — 環境變數（詞彙層守衛的前提）
這幾條看起來瑣碎，但整個「不誤寫 prod」的保證建立在它們之上。任一條破功，`PROD_` 的 hook 檢查就形同虛設。

- **環境變數名必須是字面字串。** `os.environ[prefix + "MYSQL_USERNAME"]`、`os.getenv(f"{env}_CLICKHOUSE_HOST")` 一律 **Blocker**——動態拼接讓 `PROD_` 不會出現在原始碼裡，grep 與 hook 同時失效
- **連線變數必須帶 `DEV_` 前綴。** 出現未帶前綴的舊名（`CLICKHOUSE_HOST`、`MYSQL_USER`）→ **Major**。它們合法可用，但拿到什麼完全看 `.env` 裡放了什麼，慣例對它們沒有約束力
- **`PROD_` 只能出現在 profile 宣告的 `env_mapping_path`。** 出現在任何其他檔案 → **Blocker**（hook 應已擋下；若 review 階段還看得到，代表 hook 有漏，一併回報）
- **連線目標不得寫死。** host、port、database 出現字面值 → **Major**

## C6 — 可維護性（多數落在 Minor / Nit）
- 重複程式碼（依 engine.md 第 5 節的門檻判定是否可自動修）
- 公開介面命名與回傳型別是否與套件其他部分一致
- 缺少 docstring 或型別註記

## 分級提醒
- 找不到對應 AC 或 rubric 條目的 finding → **一律降為 Nit**
- 不要為了顯得認真而硬湊意見。通過就說通過。
