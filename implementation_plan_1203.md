# 每日「開工儀表板」系統設計與實作計畫

## Goal Description

參考 `jbside.life` 的「開工儀表板」工作流，對照你目前本機已就緒的工具鏈（`gmail` 外掛、`obsidian` MCPVault、語氣分身技能、`antigravity-workflow` 技能），設計一套可每日一鍵執行的**單頁式離線 HTML 開工儀表板**與 **Obsidian 持續追蹤庫**。

每天啟動時，代理會自動掃描近期郵件、Obsidian 待辦與等待回覆清單（以及可選的日曆／LINE 匯出檔），依你的排序偏好整理成四個行動區塊，同步在 Gmail 建立草稿（不直接寄出），並輸出單一 HTML 檔案供你整天隨時回看，避免反覆切換多個視窗或重複詢問 AI 消耗 token。

---

## 現有環境盤點對照

| 原串文架構項目 | 本機目前狀態 | 對應工具／路徑 | 差距與設計對策 |
| :--- | :--- | :--- | :--- |
| **Gmail 讀信與擬稿** | **已就緒** | `gmail` plugin（已登入)  | 可直接使用 `readonly search`/`read` 讀信與 `mutate create-draft` 建草稿；嚴禁自動寄信 |
| **Obsidian 記憶庫** | **已就緒（近乎空白）** | `obsidian` MCP（`@bitbonsai/mcpvault`，目前僅 1 篇 `2026-07-07.md`） | 適合直接建立乾淨的資料夾與標準 YAML Frontmatter 欄位，無舊筆記遷移包袱 |
| **草稿語氣與決策邏輯** | **已就緒** | 語氣分身技能（可選） | 可直接呼叫「對平輩／團隊／主管」的語氣規範協助擬定 Gmail 草稿與 LINE 訊息 |
| **既有「開工」指令** | **已存在（需防衝突）** | `antigravity-workflow` | 既有「開工」會觸發專案 `AGENTS.md` / `project_notes.md` / `git status` 檢查，需區隔或整合 |
| **Google 日曆** | **未安裝** | 尚未安裝日曆外掛或 MCP | 可從 Marketplace 安裝官方 `Google Calendar` 外掛，或先以 Obsidian 截止日替代 |

---

## 資料流與整體架構

```mermaid
flowchart LR
    G["Gmail"] --> A["開工彙整代理"]
    O["Obsidian Vault (MCPVault)"] --> A
    C["Google Calendar (可選)"] --> A
    L["LINE 匯出 / Inbox (可選)"] --> A
    K["語氣分身技能規則"] --> A
    A -->|"寫回狀態與待追蹤"| O
    A -->|"建立安全草稿 (不寄出)"| G
    A -->|"產出離線單頁 HTML"| H["output/kickoff-dashboard.html"]
```

---

## User Review Required & Open Questions

> [!IMPORTANT]
> 開始實作前，需要你確認以下四項設計決策：
> 1. **觸發語與 `antigravity-workflow` 分工**：希望保留「開工」給程式專案交接，另設「每日開工」或「開工儀表板」專責這套個人儀表板；還是希望說「開工」時依目前工作區性質整合執行？
> 2. **是否納入 Google 日曆**：是否要安裝官方 `Google Calendar` 外掛來抓取今日行程，還是第一階段先以 Gmail 與 Obsidian 為主？
> 3. **LINE 訊息納入方式**：現階段傾向 (A) 定期匯出指定群組／私訊 `.txt` 讓代理讀取、(B) 有要追蹤的事項再貼進 Obsidian Inbox，還是 (C) 暫不納入 LINE？
> 4. **隱私與排序規則**：沿用隱私邊界，預設自動排除敏感標籤與驗證碼通知信；排序上是否採用你的習慣（例如：**今日截止／紅線止血 ＞ 等待他人回覆超時 ＞ 3 分鐘可解急件 ＞ 常規待辦**）？

---

## Proposed Changes

### 1. Obsidian Vault 標準目錄與筆記結構

利用目前 Vault 僅有 1 篇筆記的乾淨狀態，透過 `obsidian` MCP 建立四個標準目錄與兩份範本筆記：

* `00-Dashboard/`：存放每日產出的摘要筆記 `YYYY-MM-DD-開工摘要.md`（與 HTML 儀表板內容同步，方便手機端用 Obsidian App 檢視）。
* `01-Tasks/`：存放個人進行中任務，統一使用 YAML Frontmatter（`status: todo | doing | done`、`due: YYYY-MM-DD`、`source: gmail | line | manual`、`priority: high | normal`）。
* `02-Waiting-For/`：專門追蹤「等別人回覆／等廠商報價／等長官拍板」的卡點，包含 `waiting_on`、`last_contact` 與 `follow_up_date` 欄位，逾期自動浮上儀表板紅燈區。
* `03-Inbox-and-Logs/`：存放手動貼入的臨時碎片事項與每次開工的異動留底。

---

### 2. 新增專屬技能：`daily-kickoff-dashboard`

#### [NEW] `SKILL.md`

建立專屬技能，定義固定執行管線（Pipeline）：
1. **資料採集（唯讀安全邊界）**：
   * Gmail：搜尋近 7 天未讀、標星、或標記待處理之信件（排除敏感標籤、驗證碼 OTP 與系統垃圾通知），同時比對已寄件備份判斷哪些討論串仍在等待對方回覆。
   * Obsidian：透過 `obsidian` MCP 讀取 `01-Tasks/` 與 `02-Waiting-For/` 中未結案筆記。
   * 可選來源：讀取已核准之日曆或指定 LINE 匯出資料夾。
2. **優先序判定與防呆檢查**：
   * 依「今日截止 ＞ 逾期／卡住等待 ＞ 需長官或他人確認 ＞ 一般待辦」排序。
   * 對「已寄出超過 N 天未回」的對象自動建議跟進策略（參考語氣分身技能避免催辦反感與預留台階寫法）。
3. **草稿與訊息準備**：
   * 需要回信的郵件，僅呼叫 `gmail mutate create-draft` 建立於 Gmail 草稿匣並於儀表板標註「草稿已備妥」，絕不自動寄出。
   * 需要傳給同事／長官／家人之 LINE 提醒，直接排版為一鍵複製區塊。
4. **產出離線 HTML 儀表板**：
   * 寫入專案 `output/kickoff-dashboard.html`（單一離線檔案，內嵌 CSS 與互動勾選／複製按鈕，支援深淺色切換與本地瀏覽器 `localStorage` 暫存今日勾選狀態）。

---

### 3. 單頁 HTML「開工儀表板」介面規劃

#### [NEW] `output/kickoff-dashboard.html`（每日執行時產出／覆寫）

頁面採單欄或雙欄卡片式設計，對應你的實際工作節奏分為五個區塊：
1. **頂部狀態列**：產出時間、今日待辦總數、逾期／等回覆警示數、一鍵切換「全部／公事／待回覆」。
2. **今日截止與急件（Must Do Today）**：列出明確押死線的事項與到期項目。
3. **待回信與已備妥草稿（Gmail Action Queue）**：顯示來信摘要、建議回覆策略，並標註是否已於 Gmail 建立對應草稿。
4. **等待他人回覆與卡住追蹤（Waiting For）**：列出正在等廠商、跨處室或師長回覆的事項與已等待天數，超過設定門檻自動標黃／標紅提醒追蹤。
5. **一鍵複製 LINE 訊息區（Ready-to-Paste）**：直接列出今日需用 LINE 詢問或報備的短訊（依語氣分身技能的對象語氣寫好），點擊按鈕即可複製貼上。

---

## Verification Plan

### Automated Checks
* **Obsidian MCP 結構檢查**：確認 `obsidian list_directory` 回傳建立完成的資料夾與範本筆記，且現有 `2026-07-07.md` 完整保留未受影響。
* **Gmail 唯讀與草稿安全檢查**：以真實帳號執行一輪試跑，確認僅執行 `readonly` 查詢與最多 1 筆測試用 `mutate create-draft`（或 dry-run 預覽），且排除敏感標籤／OTP 郵件，無任何自動寄信行為。

### Manual Verification
* **瀏覽器實機檢視**：透過 CDP port `9223` 開啟產出的 `output/kickoff-dashboard.html`，確認版面排版正常、互動篩選與「一鍵複製 LINE 訊息」按鈕可正常運作，且無本機敏感憑證或財務資料外洩。
