---
name: K07-daily-kickoff-dashboard
description: 每日開工儀表板工作流：彙整 Google Calendar、Gmail（依 config.md 排除條件過濾）與 Obsidian 待辦，依「今日截止 ＞ 等待超時 ＞ 3 分鐘急件 ＞ 常規待辦」排序並產出離線單頁 HTML 與 Obsidian 摘要。使用者說「每日開工」「開工儀表板」時使用；不在一般問題或程式專案「開工」時自動觸發。
---

# 每日開工儀表板 (Daily Kickoff Dashboard)

每日固定五步彙整個人日程、信箱行動項與 Obsidian 追蹤庫，產出單頁離線 HTML 儀表板並同步寫入 Obsidian 摘要。

> **與 `antigravity-workflow` 之邊界**：
> 本技能僅在「每日開工」或「開工儀表板」時觸發；單獨說「開工」仍保留給 `antigravity-workflow` 執行程式碼專案交接（`AGENTS.md` + `project_notes.md` + `git status`）。

---

## 環境檢查（執行前必查）

每次執行「每日開工」或「開工儀表板」時，**先完成以下 5 項環境檢查**，再決定是否進入步驟 1–5：
1. **CLI 工具與連線狀態**：執行 `gcalendar --version` 與 `gmail --version` 確認兩支執行檔皆可正常回應。
   * **TLS `SEC_E_UNTRUSTED_ROOT` 自動處置**：若裸指令出現 `curl (60) schannel: SEC_E_UNTRUSTED_ROOT (0x80090325)` 或下載失敗，代表 `plugin_data` 尚未快取執行檔，請改執行外掛官方初始化腳本快取執行檔後再重測裸指令（全程僅新增快取執行檔，不修改系統憑證）：
     ```powershell
     & "$env:USERPROFILE\.gemini\config\plugins\gcalendar\skills\gcalendar\scripts\gcalendar.cmd" --version
     & "$env:USERPROFILE\.gemini\config\plugins\gmail\skills\gmail\scripts\gmail.cmd" --version
     ```
2. **外掛登入帳號**：呼叫 `list_plugin_accounts`，確認 `gcalendar` 與 `gmail` **各自至少已登入一個帳號**（若有多組帳號則依 `config.md` 指定或向使用者確認本次 `$env:AGY_ACCOUNT`）。
3. **技能設定檔 `config.md`**：檢查目前載入之技能根目錄（`<SKILL_DIR>`）是否存在 `config.md`（結構範本見同目錄 `config.example.md`）。
   * **若存在**：直接讀取內部的帳號偏好、行事曆「可讀寫」與「僅唯讀查詢」清單、Gmail 排除條件（`inbox_exclude`、`sent_exclude`）與語氣分身設定（`persona_skill`）。
   * **若不存在**：先執行 `gcalendar readonly calendars` 列出可用行事曆，向使用者詢問並確認以下三項設定：
     1. 要納入查詢的行事曆及各自的讀寫權限（可讀寫 vs 僅唯讀查詢）。
     2. Gmail 查詢是否需排除特定標籤、分類或收件者（預設不排除任何標籤或分類）。
     3. 是否指定語氣校準技能（可留空或填 `none`）：如果需要語氣校準，可以指定如「[說人話.skill](https://github.com/Raymondhou0917/speak-human-tw)」或「[女媧.skill](https://github.com/alchaincyf/nuwa-skill)」蒸餾出來的數位分身。
     確認後參照 `config.example.md` 格式自動建立 `config.md` 於技能根目錄，並確認同目錄 `.gitignore` 已忽略 `config.md`。
4. **Obsidian Vault 目錄結構**：透過 `obsidian` MCP `list_directory`（`/`）確認目標 Vault 根目錄存在 `00-Dashboard`、`01-Tasks`、`02-Waiting-For`、`03-Inbox-and-Logs` 四個目錄。
5. **渲染腳本與語氣分身**：確認 `<SKILL_DIR>\scripts\render_dashboard.py`（專案安裝為 `.agents\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py`；全域安裝為 `%USERPROFILE%\.gemini\config\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py`）與 `python`／`pythonw` 皆可存取；僅於 `config.md` 的 `persona_skill` 非 `none` 且非空時，才檢查該分身檔案是否存在。

> **檢查未通過之處理原則**：
> 若上述任一項未通過或缺少 `config.md`，**禁止逕行跳過或硬跑**，須立即以表格列出各項檢查結果與實際狀態，並**向使用者確認要如何處理**後再行執行。

---

## 核心原則與安全紅線

1. **優先序規則（嚴格套用）**：
   `P1 今日截止與急件 ＞ P2 等待他人回覆與卡點 ＞ P3 三分鐘可解急件 ＞ P4 常規待辦`
2. **Gmail 安全與隱私邊界**：
   * 查詢一律使用 `gmail readonly`，預設不排除任何標籤或分類，全數依 `config.md` 設定的 `inbox_exclude` 與 `sent_exclude` 套用排除條件，並手動過濾 OTP 驗證碼與純系統通知。
   * 需要寫回信時，若使用者要求建草稿**僅限使用 `gmail mutate create-draft`**，絕不自動寄出任何信件（`send` / `reply` 必須經明確授權）。
3. **LINE 來源邊界**：
   * 暫不自動讀取任何 LINE 檔案或外部 Webhook；儀表板僅負責產出「一鍵複製短訊區」供使用者手動複製發送。
4. **語氣校準**：
   * 若 `config.md` 的 `persona_skill` 已指定有效技能路徑，則依該分身／潤稿技能規則調整擬稿與短訊語氣；若為 `none` 則採用簡明專業商務語氣。

---

## 執行步驟

### 步驟 1：查詢 Google Calendar（3 日前至未來 7 天）
使用已確認登入之 `gcalendar` CLI 帳號，依 `config.md` 定義之「可讀寫」與「僅唯讀查詢」行事曆清單分別查詢（嚴禁寫入或異動任何唯讀行事曆；若無設定則預設僅唯讀查詢 `primary`）：

* **跨日活動防漏規則**：將 `<START_RFC3339>` 設為 **3 天前 `00:00:00+08:00`**（`<END_RFC3339>` 為 7 天後 `23:59:59+08:00`），避免多日活動或起始日早於今日但尚未截止之事項（如 `12/07 ~ 12/11`）被起日界線濾除；取得結果後僅保留「結束日 `>= 今日`」或「主旨／說明內含進行中截止日 `>= 今日`」之行程。

範例指令（將 `<START_RFC3339>` 與 `<END_RFC3339>` 換成當地時間 `+08:00`）：
```powershell
gcalendar readonly events --cal <CALENDAR_ID> --start <START_RFC3339> --end <END_RFC3339> --max 50 --json
```

### 步驟 2：查詢 Gmail（唯讀）
使用已確認登入之 `gmail` CLI 帳號執行，並帶入 `config.md` 中的 `inbox_exclude`（`<INBOX_EXCLUDE>`）與 `sent_exclude`（`<SENT_EXCLUDE>`）（若欄位為空則不附加任何排除條件；**禁止**以迴圈逐筆執行 `readonly get <id>`，且對 `readonly read`／`get-thread` **勿加 `--json`** 以免輸出原始 base64 膨脹上下文；若查詢字串以 `-` 開頭，請於查詢字串前加 `--`）：
1. 近 7 日重要／未讀／標星來信討論串摘要（單次呼叫取得主旨、寄件人與 80 字摘要）：
   `gmail readonly threads "newer_than:7d <INBOX_EXCLUDE> (is:unread OR is:starred OR in:inbox)" --max 30`
2. 近 14 日已寄出項目（比對哪些討論串仍在等待對方回覆）：
   `gmail readonly threads "in:sent newer_than:14d <SENT_EXCLUDE>" --max 20`
3. 針對關鍵討論串執行 `gmail readonly get-thread <THREAD_ID>`（或依關鍵字批次檢視 `gmail readonly read "<query>" --max 5`）讀取乾淨純文字內文，手動剔除 OTP／雙重驗證／純系統通知；僅於單封特殊 MIME 信件純文字缺漏時例外使用 `gmail readonly get <MESSAGE_ID>`。
4. 基礎設施維護偵測：若來信出現「停電」、「網路斷線」、「斷網」，或電力相關維護、網路相關維護通知，於彙整結果時主動標記並詢問使用者是否要將該維護時段加入 `config.md` 所列之「可讀寫」Google Calendar。

### 步驟 3：讀取 Obsidian 追蹤庫、前日與當日摘要
透過 `obsidian` MCP：
1. `list_directory` 檢查 `01-Tasks` 與 `02-Waiting-For`（以及 `03-Inbox-and-Logs` 內手動新增筆記）。
2. `read_note` 讀取所有非 `_TEMPLATE.md` 且未結案（`status != done`）之任務與等待回覆筆記，並記錄其相對路徑（供步驟 5 `note_path` 聯動寫回）。
3. `list_directory` 檢查 `00-Dashboard` 並以 `read_note` 區分讀取兩類摘要：
   * **近期前幾日摘要**（日期**嚴格小於**今日的最近 **3 份** `YYYY-MM-DD-開工摘要.md`，不足 3 份則全讀）：
     * 逐項比對這 3 份摘要中的項目；凡在較早摘要仍為 `[ ]`，且於後續較新摘要、`01-Tasks/`、`02-Waiting-For/` 或 Gmail 寄件備份中均未見 `[x]`／`done` 結案證據者，**禁止靜默略過**，一律自動承接回今日待辦（或於彙整回覆單獨列出請使用者確認是否已結案）。
     * 註：`render_dashboard.py` 計算「昨日完成率」仍只讀取最近 1 份前日摘要。
   * **當日既有摘要**（若今日 `YYYY-MM-DD-開工摘要.md` 已存在，代表同日第 2 次以上補收信更新）：讀取當日既有勾選狀態，作為本次合併基底。

### 步驟 4：分類排序、Top 3 / DoD、同日合併與擬稿
1. 彙整 Calendar、Gmail 與 Obsidian 項目，去重後依 `P1 ＞ P2 ＞ P3 ＞ P4` 排序。
2. **每日 Top 3 聚焦與明確 DoD**：從今日清單挑出最多 **3 項** 最關鍵事項標記 `"top3": true`（作為「今日核心 3 件事／忙日保底目標」）；所有 Top 3 與 P1/P2 項目必填 15–25 字動詞句 `"dod"`（明確完成定義），避免模糊待辦。
3. **同日多時段更新合併規則**：若同一天第 2 次以上執行「每日開工」，保留當日上午已勾選 `[x]` 的項目（於 JSON 保留原項並設 `"done": true`，不可刪除，以免隔日計算昨日完成率時漏算分子分母），儘量沿用既有任務 `id`，再併入新收郵件或最新狀態。
4. 若有新發現且跨日需追蹤之等待回覆或待辦，視需要寫入或更新 Obsidian `01-Tasks/` 與 `02-Waiting-For/`（沿用對應 `_TEMPLATE.md` frontmatter 格式），並於彙整 JSON 對應任務填入 `note_path`（相對於 Vault 根目錄）。
5. 依 `config.md` 指定的 `persona_skill`（若為 `none` 則用一般商務禮貌語氣）為重要未回郵件擬定建議回覆大綱（若使用者要求建草稿，使用 `gmail mutate create-draft`），並整理成一鍵複製短訊。

### 步驟 5：產出 HTML 儀表板、Obsidian 每日摘要與獨立同步服務
1. 將彙整 JSON 存於工作區或大腦 `scratch/` 目錄（如 `kickoff-YYYY-MM-DD.json`）。`tasks` 物件必須使用以下 4 個標準鍵名（勿使用 `p4_routine` 等未定義鍵名）：
   * `p1_due_today`（P1 今日截止與急件）
   * `p2_waiting_overdue`（P2 等待他人回覆與卡點）
   * `p3_quick_3min`（P3 三分鐘可解急件）
   * `p4_normal`（P4 常規待辦）
2. 執行目前技能根目錄 `<SKILL_DIR>\scripts\render_dashboard.py` 輸出單頁離線 HTML 至 Obsidian Vault 的 `00-Dashboard/kickoff-dashboard.html`（省略 `--output` 時會自動解析 `%USERPROFILE%\.gemini\config\mcp_config.json` 內的 Obsidian Vault 路徑，相容直接路徑與 `npx` 參數格式，並自動讀取 `00-Dashboard/` 前一工作日摘要計算「昨日完成率」KPI）：
   ```powershell
   # 專案安裝路徑（或替換為全域路徑 %USERPROFILE%\.gemini\config\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py）
   python ".agents\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py" --input "<JSON_PATH>"
   ```
3. 同步透過 `obsidian` MCP `write_note` 寫入 `00-Dashboard/YYYY-MM-DD-開工摘要.md`：
   * 待辦項目統一使用 `* [ ] **標題**`（或 `- [ ] **標題**`），且標題與 JSON `title` 完全一致，確保手機端檢視與 `[儲存狀態]` 寫回一致。
   * 若於文首加入「今日核心 3 件事（Top 3）」速覽，須使用編號清單（`1. ...`）而非 `* [ ]`，避免隔日計算完成率重複計數；同日重跑覆寫時須保留上午已 `[x]` 項目並更新 `generated_at`。
4. 每次執行「每日開工」時，以脫離對話生命週期之 `pythonw` 啟動本機同步服務（內建 `/health` 偵測，若 `127.0.0.1:8765` 已運行則自動跳過不重複啟動；CORS 僅放行 `127.0.0.1:8765`、`localhost:8765` 與雙擊 `file:///` 之 `Origin: null`），確保直接雙擊 `kickoff-dashboard.html` 時右上角 `[儲存狀態]` 按鈕可寫回當日摘要與獨立筆記 frontmatter：
   ```powershell
   # 專案安裝路徑（若為全域安裝，改為 "$env:USERPROFILE\.gemini\config\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py"）
   Start-Process -FilePath "pythonw" -ArgumentList "`"$(Resolve-Path '.agents\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py')`" --serve --port 8765" -WindowStyle Hidden
   ```
5. 其他客製化處理步驟請參見 `config.md`。
