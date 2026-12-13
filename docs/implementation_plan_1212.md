# K07-daily-kickoff-dashboard `config.md` 設定外抽與雙版本統一實作計畫（修訂版）

## Goal Description

將本機專案版 `.agents/skills/K07-daily-kickoff-dashboard/SKILL.md` 與收藏版 `K07-daily-kickoff-dashboard/SKILL.md` 完全統一為單一規格，並把所有個人／機器／專案專屬設定抽離至技能根目錄的 `config.md`：
1. **預設零硬編碼**：`SKILL.md` 不預設排除任何 Gmail 標籤或分類，亦不寫死特定日曆 ID、個人帳號或特定數位分身名稱。
2. **環境檢查動態載入與引導**：執行「每日開工」前先檢查技能根目錄是否存在 `config.md`；存在則直接載入，不存在則於環境檢查階段互動詢問使用者並自動建立（含語氣校準分身標準提示）。
3. **機敏防護**：於兩個技能根目錄建立 `.gitignore` 忽略 `config.md`，並附無敏感資訊之 `config.example.md` 作為範本；實際含個人設定的 `config.md` 僅存在於本機專案技能目錄。

---

## 現有雙版本差異與修訂對照

| 差異項目 | 修訂前 | 修訂後（雙版本 `SKILL.md` 100% 統一） |
| :--- | :--- | :--- |
| **行事曆清單與讀寫權限** | 本機寫死多個專屬日曆 ID；通用版無預設 | 全部改由 `config.md` 指定（缺失時於環境檢查列出日曆詢問建立） |
| **Gmail 排除條件** | 舊版寫死特定排除標籤、分類與收件者條件 | `SKILL.md` **預設不排除任何標籤或分類**；所有排除條件全數由 `config.md`（`inbox_exclude`、`sent_exclude`）控制 |
| **語氣分身設定** | 舊版寫死特定數位分身技能路徑 | 自 `SKILL.md` 移除硬編碼，改由 `config.md` 的 `persona_skill` 設定；於環境檢查標準提示「說人話.skill」與「女媧.skill」 |
| **渲染腳本路徑** | 本機 `.agents\skills\...` vs 全域 `%USERPROFILE%\.gemini\config\skills\...` | 統一改為「以目前載入之技能根目錄為準（專案安裝 `.agents\skills\...`、全域安裝 `%USERPROFILE%\.gemini\config\skills\...`）」 |

---

## 設定載入流程

```mermaid
flowchart TD
    Start["觸發「每日開工」"] --> CheckCLI["環境檢查 1：CLI 與 TLS 快取驗證"]
    CheckCLI --> CheckAuth["環境檢查 2：list_plugin_accounts 確認已登入帳號"]
    CheckAuth --> CheckCfg{"技能根目錄存在 config.md？"}
    CheckCfg -->|"是"| LoadCfg["讀取 config.md（行事曆權限、Gmail 排除、語氣分身）"]
    CheckCfg -->|"否"| AskUser["列出日曆並詢問行事曆權限、Gmail 排除與語氣校準分身（附說人話／女媧提示）"]
    AskUser --> WriteCfg["依回覆產生 config.md（受 .gitignore 忽略）"]
    WriteCfg --> CheckVault["環境檢查 4–5：Obsidian 目錄與渲染腳本"]
    LoadCfg --> CheckVault
    CheckVault --> RunSteps["執行步驟 1–5 產出儀表板與摘要"]
```

---

## Proposed Changes

### 1. 統一雙版本 `SKILL.md`（100% 同構）

#### [MODIFY] `<本機專案技能目錄>/SKILL.md`
#### [MODIFY] `<技能收藏目錄>/SKILL.md`

兩份 `SKILL.md` 同步改為完全一致內容：
1. **YAML Frontmatter `description`**：將寫死排除項的描述改為 `Gmail（依 config.md 排除條件過濾）`。
2. **環境檢查（執行前必查）**：
   * **項目 1（CLI 工具與連線狀態）**：維持 `gcalendar --version`、`gmail --version` 與 `SEC_E_UNTRUSTED_ROOT` 官方初始化腳本快取處置。
   * **項目 2（外掛帳號）**：確認 `gcalendar` 與 `gmail` 各自至少已登入一個帳號。
   * **項目 3（本機設定檔 `config.md`）**：
     * 檢查目前技能根目錄是否存在 `config.md`（若無則可參照同目錄 `config.example.md`）。
     * **存在**：直接讀取內部的帳號偏好、行事曆可讀寫／唯讀清單、Gmail 排除條件及語氣分身路徑。
     * **不存在**：先以 `gcalendar readonly calendars` 列出可用行事曆，向使用者詢問並確認：
       1. 要納入查詢的行事曆及各自的讀寫權限（可讀寫 vs 僅唯讀）。
       2. Gmail 查詢是否需排除特定標籤、分類或收件者（預設不排除任何標籤或分類）。
       3. 是否指定語氣校準技能，並標準提示：
          > 如果需要語氣校準，可以指定如「[說人話.skill](https://github.com/Raymondhou0917/speak-human-tw)」或「[女媧.skill](https://github.com/alchaincyf/nuwa-skill)」蒸餾出來的數位分身。
       確認後自動於技能根目錄建立 `config.md`，並確認 `.gitignore` 已排除 `config.md`。
   * **項目 4（Obsidian Vault 目錄結構）**：檢查 `00-Dashboard`、`01-Tasks`、`02-Waiting-For`、`03-Inbox-and-Logs`。
   * **項目 5（渲染腳本與語氣分身）**：確認本技能目錄下的 `scripts\render_dashboard.py` 與 `python`／`pythonw` 可用；僅於 `config.md` 的 `persona_skill` 非 `none` 時才檢查該分身檔案是否存在。
3. **核心原則與步驟 1、2、4、5**：
   * **核心原則 2（Gmail 安全與隱私邊界）**：查詢一律使用 `gmail readonly`，預設不排除任何標籤或分類，依 `config.md` 的 `inbox_exclude`／`sent_exclude` 套用排除條件，並手動過濾 OTP 驗證碼與純系統通知；擬稿僅限 `gmail mutate create-draft`。
   * **核心原則 4（語氣校準）**：若 `config.md` 已指定 `persona_skill` 則依其規則校準語氣；若為 `none` 則使用簡明專業商務語氣。
   * **步驟 1（Google Calendar）**：依 `config.md` 定義的可讀寫與僅唯讀行事曆清單查詢（維持 `T-3d` 至 `T+7d` 跨日防漏規則）。
   * **步驟 2（Gmail）**：將 `config.md` 的 `inbox_exclude` 與 `sent_exclude` 拼入 `gmail readonly threads` 查詢條件（為空則不附加任何排除條件）：
     * 來信：`gmail readonly threads "newer_than:7d <INBOX_EXCLUDE> (is:unread OR is:starred OR in:inbox)" --max 30`
     * 寄件：`gmail readonly threads "in:sent newer_than:14d <SENT_EXCLUDE>" --max 20`
   * **步驟 5（渲染與同步服務）**：註明以目前技能根目錄之 `scripts\render_dashboard.py` 執行（專案安裝為 `.agents\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py`；全域安裝為 `%USERPROFILE%\.gemini\config\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py`）。

---

### 2. 建立 `.gitignore`、`config.example.md` 與本機專屬 `config.md`

#### [NEW] `.gitignore`（同步建立於兩個技能根目錄）
* `<本機專案技能目錄>\.gitignore`
* `<技能收藏目錄>\.gitignore`

```gitignore
# Local machine / project-specific sensitive configuration
config.md
```

#### [NEW] `config.example.md`（同步建立於兩個技能根目錄，預設不含任何機敏資訊與排除條件）
* `<本機專案技能目錄>\config.example.md`
* `<技能收藏目錄>\config.example.md`

```markdown
# K07-daily-kickoff-dashboard 本機設定範本

> 請複製為同目錄下的 `config.md` 並填入實際值（`config.md` 已列入 `.gitignore`，不會被 Git 追蹤）。

## 1. 外掛帳號（單帳號可留空）
- gcalendar_account: ""
- gmail_account: ""

## 2. Google Calendar 權限清單
### 可讀寫（查詢行程，且於維護通知確認新增或經授權寫入時使用）
- `primary`（主要日曆）

### 僅唯讀查詢（嚴禁寫入或異動）
- `<CALENDAR_ID_1>`（日曆名稱 1）

## 3. Gmail 排除條件（留空代表預設不排除任何標籤或分類）
- inbox_exclude: ""
- sent_exclude: ""

## 4. 語氣分身技能（不使用請填 `none`）
> 如果需要語氣校準，可以指定如「[說人話.skill](https://github.com/Raymondhou0917/speak-human-tw)」或「[女媧.skill](https://github.com/alchaincyf/nuwa-skill)」蒸餾出來的數位分身。
- persona_skill: "none"
```

#### [NEW] `config.md`（**僅建立於本機專案技能根目錄**，收藏目錄**不建立**）
* `<本機專案技能目錄>\config.md`

```markdown
# K07-daily-kickoff-dashboard 本專案設定（機敏，已列入 .gitignore）

## 1. 外掛帳號（單帳號可留空）
- gcalendar_account: "<USER_EMAIL>"
- gmail_account: "<USER_EMAIL>"

## 2. Google Calendar 權限清單
### 可讀寫（查詢行程，且於維護通知確認新增或經授權寫入時使用）
- `primary`（主要日曆，或指定 `<USER_EMAIL>`）

### 僅唯讀查詢（嚴禁寫入或異動）
- `<HOLIDAY_CALENDAR_ID>`（節慶假日）
- `<CALENDAR_ID_2>`（共用行事曆 A）
- `<CALENDAR_ID_3>`（共用行事曆 B）

## 3. Gmail 排除條件
- inbox_exclude: "-label:<EXCLUDED_LABEL_1> -label:<EXCLUDED_LABEL_2> -to:<EXCLUDED_RECIPIENT> -category:promotions -category:social"
- sent_exclude: "-label:<EXCLUDED_LABEL_1> -label:<EXCLUDED_LABEL_2> -to:<EXCLUDED_RECIPIENT>"

## 4. 語氣分身技能（本機未安裝，設為 none）
- persona_skill: "none"
```

---

## Verification Plan

### Automated Checks
1. **雙版本完全同構驗證**：比對本機專案版與收藏版的 `SKILL.md`、`.gitignore`、`config.example.md` SHA-256 雜湊值完全一致。
2. **機敏零外洩檢查**：
   * 確認 `config.md` 僅存在於本機專案技能目錄，收藏目錄為 `False`。
   * 掃描 `SKILL.md` 與 `config.example.md`，確認不含個人信箱、專屬標籤、個人數位分身名稱或特定日曆 ID。
3. **`.gitignore` 規則實測**：於暫存目錄以 `git check-ignore -v config.md` 確認 `config.md` 被 `.gitignore` 確實忽略，且 `SKILL.md` 與 `config.example.md` 正常受追蹤。
4. **渲染腳本自檢**：執行 `python ".agents\skills\K07-daily-kickoff-dashboard\scripts\render_dashboard.py" --self-test` 確認 `SELF-TEST PASSED`。
