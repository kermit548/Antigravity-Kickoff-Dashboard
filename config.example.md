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
