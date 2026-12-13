# K07-daily-kickoff-dashboard 寫回同步、可攜性改造與跨日防漏實作計畫

## Goal Description

彙整 `v1.0.0` 上線後於 `2026-12-04` 至 `2026-12-10` 期間進行的兩階段關鍵演進：
1. **寫回同步與可攜性改造（2026-12-04）**：解決離線 HTML 勾選無法跨日保存、跨機路徑寫死、停電／斷網維護漏接與白天動態更新需求。
2. **結構風險修正、Vocus 方向一導入與跨日防漏修補（2026-12-09 – 2026-12-10）**：強化 Vault 路徑解析與 Obsidian 寫回、對齊 Gmail CLI 純文字呼叫、實作 `pythonw` 獨立同步服務與 `file:///` CORS 放行、導入「Top 3／DoD／昨日完成率」與同日合併規則，並補齊跨日行事曆與前日摘要防漏邊界。

---

## 第一部分：寫回同步與可攜性改造（2026-12-04）

1. **加上 `[儲存狀態]` 按鈕，解決勾選完隔天又復活的問題**
   * 初版離線網頁的勾選刪除線僅存於瀏覽器 `localStorage`；待回信件雖可在隔天掃描寄件備份自動結案，但透過電話或通訊軟體解決的非郵件待辦隔天重跑會再度出現。
   * 於儀表板右上角新增 `[儲存狀態]` 按鈕，由本機同步服務將網頁勾選直接寫回 Obsidian 當日摘要的 `[x]` 標記；若本機服務未啟動，則自動降級為「複製已完成清單到剪貼簿」，方便收工時一鍵貼回結案。

2. **HTML 直接輸出進 Obsidian，路徑全面環境變數化**
   * 將預設輸出位置從單一工作區 `output/` 改至 Obsidian Vault 的 `00-Dashboard/kickoff-dashboard.html`，隨雲端同步跨機存取。
   * 將技能說明檔中的本機絕對路徑改為 `%USERPROFILE%` 等環境變數，確保跨 Windows 電腦可無痛接手執行。

3. **加入「停電／斷網維護」雷達**
   * 於 Gmail 掃描規則新增基礎設施維護偵測：凡來信出現「停電」、「網路斷線」、「斷網」或電力／網路維護關鍵字，彙整時單獨標記提醒，並主動詢問使用者是否將填表截止日或施工時段寫入 Google Calendar。

4. **白天動態更新與跨對話連動**
   * 支援當日產出面板後的盤中動態調整：若使用者於其他對話完成任務、主管已代發公告或確認非屬業務，回頭回報最新進度即可即時重算優先級、移除已結案項目並同步勾選 Obsidian。

---

## 第二部分：結構風險修正、Vocus 方向一導入與跨日防漏修補（2026-12-09 – 2026-12-10）

### 1. 結構風險修正與方案 A 獨立同步服務
* **Vault 路徑相容解析**：`render_dashboard.py` 新增 `_pick_vault_from_args()`，反向掃描 `mcp_config.json` 中 `mcpServers.obsidian.args` 並略過 `-` 旗標與 `@` npm 套件名稱，同時相容直接 `mcpvault.cmd <dir>` 與 `npx -y @bitbonsai/mcpvault <dir>` 兩種設定格式。
* **Obsidian 獨立筆記聯動寫回**：任務支援選填 `note_path`（含路徑穿越與 `_TEMPLATE.md` 防護），由 `_update_linked_note()` 同步更新 `01-Tasks/` 與 `02-Waiting-For/` 筆記之 YAML Frontmatter `status`（`done` / `todo` / `waiting`）；放寬正則同時支援 `* [ ]` 與 `- [ ]`，並回傳 `matched_count`、`unmatched_titles` 與 `notes_updated`。
* **Gmail CLI 純文字對齊**：移除易造成上下文膨脹的 `--json` 與逐封 `readonly get` 迴圈，改用 `gmail readonly threads`、`gmail readonly get-thread <THREAD_ID>` 與 `gmail readonly read` 純文字批次讀取。
* **方案 A 獨立同步服務與 CORS 收斂**：新增 `_ExclusiveHTTPServer`（`allow_reuse_address = False`）、`/health` 端點與重複啟動防護（`ALREADY_RUNNING`）；`SKILL.md` 改以脫離對話生命週期的 `Start-Process pythonw` 啟動，CORS 僅放行 `127.0.0.1:<port>`、`localhost:<port>` 與雙擊 `file:///` 之 `Origin: null`，其餘來源回傳 `403`。

### 2. Vocus 效率框架「方向一」與同日多時段合併規則
* **建立 `future.md` 路線圖**：對照個人效率系統框架整理四階段改善路線圖與導入進度總表，優先實作短期高槓桿之「方向一」。
* **昨日完成率 KPI**：`render_dashboard.py` 新增 `_calc_yesterday_completion()`，自動掃描 `00-Dashboard/` 內日期嚴格小於今日的最近一份 `YYYY-MM-DD-開工摘要.md` 計算 `[x] / 總數`（可跨週末自動抓週五紀錄，並排除編號清單）。
* **今日核心 3 件事（Top 3）與明確 DoD**：新增置頂 `今日核心 3 件事（Top 3）` 速覽卡與「今日 Top 3（保底）」篩選鈕（雙向同步勾選並避免寫回重複計數）；為 Top 3 與 P1/P2 任務強制填入 15–25 字動詞句 `"dod"`。
* **同日多時段重跑合併**：當日第 2 次以上執行「每日開工」時，於 JSON 保留上午已勾選項目並設 `"done": true`，沿用既有任務 `id`，確保隔日計算昨日完成率時分母與分子準確。

### 3. 跨日遺漏修補
* **Google Calendar 跨日防漏**：將查詢起迄範圍改為 **`T-3d 00:00:00+08:00` 至 `T+7d 23:59:59+08:00`**，並保留「結束日 `>= 今日`」或「主旨／說明含進行中截止日 `>= 今日`」之行程，避免多日進行中活動被起日界線濾除。
* **Obsidian 近 3 份摘要回溯**：步驟 3 改為自動讀取日期嚴格小於今日的最近 **3 份** `YYYY-MM-DD-開工摘要.md`，凡未見 `[x]`／`done` 結案證據者一律承接或單獨列出確認，禁止靜默漏接。

---

## Verification Plan

1. **渲染與寫回自檢**：執行 `python scripts/render_dashboard.py --self-test` 確認 HTML 渲染、XSS 跳脫、昨日完成率計算與 Markdown／Frontmatter 寫回通過。
2. **HTTP 同步服務測試**：驗證 `--serve` 啟動後 `/health` 回應正常、重複啟動回傳 `ALREADY_RUNNING`、允許 `Origin: null` 寫回並拒絕非本機來源（`403`）。
