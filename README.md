# Antigravity Kickoff Dashboard（每日開工儀表板）

方格子介紹文：[【AI應用】透過 Antigravity 官方外掛打造每日開工面板](https://vocus.cc/article/6b166c95fd89780001db48fe)

> 一句「每日開工」，透過 Google Antigravity 串接官方 **Gmail**、**Google Calendar** 外掛與 **Obsidian（MCPVault）**，自動盤點行程、未回郵件、等待卡點與跨日待辦，產出純離線單頁 HTML 儀表板與 Obsidian 每日摘要。
* 原靈感來源：[Threads `@jbside.life`「開工儀表板」工作流](https://www.threads.com/@jbside.life/post/DgZfmsXkm_b)
---

## 核心理念與解決痛點

每天早上開始工作前，最耗心力的往往不是執行任務本身，而是在信箱、行事曆與筆記軟體之間來回切換、回想「昨天哪件事還沒收尾」、「哪封信寄出去等對方回覆好幾天了」。

本技能參考 Threads 上 `@jbside.life` 分享的開工儀表板架構，專為 **Google Antigravity**（Windows 11 環境為主）打造，將每日早上的資訊盤點壓縮為單一指令：

* **純離線單頁 HTML**：僅使用 Python 標準函式庫渲染 `kickoff-dashboard.html`，無任何第三方套件依賴，雙擊即可在瀏覽器開啟。
* **四層優先序強制分類**：依 `P1 今日截止與急件 ＞ P2 等待他人回覆與卡點 ＞ P3 三分鐘可解急件 ＞ P4 常規待辦` 自動排序去重。
* **每日 Top 3 與明確 DoD**：鎖定「今日核心 3 件事（忙日保底目標）」，為關鍵任務附上 15–25 字動詞句完成定義（DoD），並自動計算「昨日完成率」KPI。
* **狀態雙向寫回**：面板右上角 `[儲存狀態]` 透過本機背景同步服務（`pythonw`），將網頁勾選直接寫回 Obsidian 當日摘要與對應筆記 YAML Frontmatter；未啟動服務時自動降級為剪貼簿複製模式。
* **設定與指令分離（隱私防呆）**：所有個人帳號、日曆權限清單、Gmail 排除規則與語氣分身路徑均抽離至受 `.gitignore` 保護的 `config.md`，技能主體 `SKILL.md` 零硬編碼、可直接跨機同步或開源分享。

---

## 系統架構與執行流程

```mermaid
flowchart TD
    Start["觸發「每日開工」或「開工儀表板」"] --> Env["環境檢查（5 項必查）"]
    Env -->|"載入或互動建立 config.md"| Step1["步驟 1：查詢 Google Calendar（T-3d 至 T+7d）"]
    Step1 --> Step2["步驟 2：唯讀查詢 Gmail（含停電／斷網維護偵測）"]
    Step2 --> Step3["步驟 3：讀取 Obsidian 追蹤庫與近 3 份前日摘要"]
    Step3 --> Step4["步驟 4：分類排序、Top 3 / DoD、同日合併與擬稿"]
    Step4 --> Step5["步驟 5：產出 HTML 儀表板、Obsidian 摘要與啟動同步服務"]
    Step5 --> Custom["選用：執行 config.md 內定義之客製化步驟"]
```

---

## 檔案結構

```text
K07-daily-kickoff-dashboard/
├── SKILL.md                  # 技能主體規格（環境檢查、安全紅線與執行步驟）
├── config.example.md         # 本機設定檔範本（複製為 config.md 後填入個人設定）
├── .gitignore                # 預設忽略 config.md，防止機敏設定誤上傳
├── README.md                 # 本說明文件
├── docs/
│   ├── future.md             # 未來改善路線圖（4 階段效率框架導入進度）
│   └── implementation_plan_*.md  # 各階段系統設計與實作紀錄
└── scripts/
    └── render_dashboard.py   # 單頁離線 HTML 渲染器與本機同步 HTTP 服務
```

---

## 前置需求與環境準備

1. **Google Antigravity 外掛**：
   * 自 Marketplace 安裝並登入官方 **Gmail** 與 **Google Calendar** 外掛。
2. **Obsidian（MCPVault）**：
   * 若先前曾安裝過 [Antigravity 懶人包-科米擴增版](https://github.com/kermit548/antigravity-lazy-pack) 即包含在內。
   * 設定 `%USERPROFILE%\.gemini\config\mcp_config.json` 連接 `obsidian` MCP。
   * 建議於 Vault 根目錄建立四個標準資料夾：
     * `00-Dashboard/`：每日 `YYYY-MM-DD-開工摘要.md` 與 `kickoff-dashboard.html`
     * `01-Tasks/`：跨日進行中任務筆記
     * `02-Waiting-For/`：等待他人回覆／卡點追蹤筆記
     * `03-Inbox-and-Logs/`：手動貼入之碎片待辦與紀錄
3. **Python 環境**：
   * 支援 Python 3（含 `python` 與 `pythonw`），渲染腳本完全採用標準函式庫，無需 `pip install`。

---

## 快速開始

### 1. 安裝技能
將本資料夾放入你的 Antigravity 技能目錄：
* **專案級安裝**：`<專案根目錄>/.agents/skills/K07-daily-kickoff-dashboard/`
* **全域安裝**：`%USERPROFILE%\.gemini\config\skills\K07-daily-kickoff-dashboard/`

### 2. 建立本機設定檔 `config.md`（選用，亦可首次執行時互動建立）
複製 `config.example.md` 為同目錄下的 `config.md`，依需求填入：
* **外掛帳號**：`gcalendar_account`、`gmail_account`（單帳號可留空）
* **Google Calendar 權限清單**：區分「可讀寫」與「僅唯讀查詢」日曆 ID
* **Gmail 排除條件**：`inbox_exclude`、`sent_exclude`（預設留空，不排除任何標籤或分類）
* **語氣分身技能**：`persona_skill`（預設 `none`；如需語氣校準，可指定如「[說人話.skill](https://github.com/Raymondhou0917/speak-human-tw)」或「[女媧.skill](https://github.com/alchaincyf/nuwa-skill)」蒸餾出來的數位分身）
* **客製化處理步驟**：可於 `config.md` 自行擴充步驟 6 以上之個人自動化規則

### 3. 觸發執行
在 Antigravity 對話中輸入：
* `每日開工` 或 `開工儀表板`

> 觸發詞刻意與 [Antigravity 懶人包-科米擴增版](https://github.com/kermit548/antigravity-lazy-pack) 的 `05-workflow` 啟動關鍵詞 `開工` 分離，避免兩者衝突。

---

## 安全與防呆設計

1. **全程唯讀優先**：Gmail 僅使用 `gmail readonly` 查詢，嚴禁自動寄信；需要擬稿時僅限 `gmail mutate create-draft` 建立草稿。
2. **日曆讀寫隔離**：僅對 `config.md` 明確授權「可讀寫」之日曆執行寫入確認，唯讀日曆嚴禁異動。
3. **本機同步服務安全邊界**：`render_dashboard.py --serve` 僅綁定 `127.0.0.1:8765`，CORS 僅放行本機來源與雙擊 `file:///` 之 `Origin: null`，其餘跨來源請求一律回傳 `403`。
4. **跨日防漏與同日合併**：行事曆自動回溯 `T-3d` 避免進行中的多日活動被截斷；Obsidian 自動比對近 3 份前日摘要防止未結案項目靜默消失；同日多次重跑會保留當日上午已勾選的 `[x]` 項目，維持昨日完成率分母準確性。
5. **CLI TLS 快取自動處置**：若 Windows 環境首次呼叫裸指令出現 `SEC_E_UNTRUSTED_ROOT`，`SKILL.md` 環境檢查流程會引導改以官方外掛 `.cmd` 腳本完成執行檔快取，不更動系統憑證。
