#!/usr/bin/env python3
"""Render a self-contained offline daily kickoff dashboard HTML from JSON."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PRIORITY_GROUPS = [
    ("p1_due_today", "P1 今日截止與急件", "p1", "今日截止 / 不可延後紅線"),
    ("p2_waiting_overdue", "P2 等待他人回覆與卡點", "p2", "超時或待追進度"),
    ("p3_quick_3min", "P3 三分鐘可解急件", "p3", "順手即可結案"),
    ("p4_normal", "P4 常規待辦", "p4", "排程推進項目"),
]

TASK_KEY_ALIASES = {
    "p4_routine": "p4_normal",
}


def _normalize_tasks(tasks_obj: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Normalize task group keys, folding known aliases and warning on unknown keys."""
    canonical = {k: list(tasks_obj.get(k) or []) for k, _, _, _ in PRIORITY_GROUPS}
    known_keys = set(canonical) | set(TASK_KEY_ALIASES)
    for alias, target in TASK_KEY_ALIASES.items():
        extra = tasks_obj.get(alias)
        if extra:
            print(f"[WARN] tasks.{alias} mapped to tasks.{target}; please use {target}.", file=sys.stderr)
            canonical[target].extend(extra)
    for key, val in tasks_obj.items():
        if key not in known_keys and val:
            print(f"[WARN] Unrecognized tasks key '{key}' ignored by dashboard renderer.", file=sys.stderr)
    return canonical


def _esc(val: Any) -> str:
    """Escape text safely for HTML text nodes and attributes."""
    if val is None:
        return ""
    return html.escape(str(val), quote=True)


def _safe_url(url: Any) -> str:
    """Allow only http/https URLs; reject unsafe schemes such as javascript:."""
    if not isinstance(url, str):
        return ""
    stripped = url.strip()
    if stripped.startswith(("https://", "http://")):
        return html.escape(stripped, quote=True)
    return ""


def _render_events(events: list[dict[str, Any]]) -> str:
    if not events:
        return '<div class="empty">近七日暫無工作相關日曆行程</div>'
    rows = []
    for ev in events:
        date_s = _esc(ev.get("date", ""))
        time_s = _esc(ev.get("time", "全天"))
        title = _esc(ev.get("title", "未命名行程"))
        cal = _esc(ev.get("calendar", ""))
        loc = _esc(ev.get("location", ""))
        loc_html = f'<span class="meta">地點：{_esc(ev.get("location"))}</span>' if loc else ""
        rows.append(
            f'<div class="event-row">'
            f'<span class="badge cal">{cal}</span>'
            f'<span class="ev-date">{date_s} {time_s}</span>'
            f'<span class="ev-title">{title}</span>'
            f"{loc_html}"
            f"</div>"
        )
    return "\n".join(rows)


def _render_task_items(items: list[dict[str, Any]], key: str, top3_ids: set[str] | None = None) -> str:
    if not items:
        return '<div class="empty">目前沒有此優先級項目</div>'
    cards = []
    top3_set = top3_ids or set()
    for idx, item in enumerate(items):
        raw_id = str(item.get("id") or f"{key}-{idx}")
        tid = _esc(raw_id)
        title = _esc(item.get("title", "未命名任務"))
        note = _esc(item.get("note", ""))
        dod = _esc(item.get("dod", ""))
        src = _esc(item.get("source", ""))
        due = _esc(item.get("due", ""))
        waiting_on = _esc(item.get("waiting_on", ""))
        days = item.get("days")
        link = _safe_url(item.get("link", ""))
        note_path = _esc(item.get("note_path", ""))
        is_top3 = bool(item.get("top3")) or (raw_id in top3_set)
        pre_done = bool(item.get("done"))

        note_path_attr = f' data-note-path="{note_path}"' if note_path else ""
        top3_attr = ' data-top3="true"' if is_top3 else ""
        done_cls = " done" if pre_done else ""
        checked_attr = " checked" if pre_done else ""

        tags = []
        if is_top3:
            tags.append('<span class="badge top3">Top 3</span>')
        if src:
            tags.append(f'<span class="badge">{src}</span>')
        if due:
            tags.append(f'<span class="badge warn">截止 {due}</span>')
        if waiting_on:
            wait_txt = f"等 {waiting_on}" + (f"（已等 {int(days)} 天）" if isinstance(days, (int, float)) else "")
            tags.append(f'<span class="badge wait">{wait_txt}</span>')
        link_html = f'<a class="ext-link" href="{link}" target="_blank" rel="noopener noreferrer">開啟來源</a>' if link else ""
        dod_html = f'<div class="task-dod"><strong>完成定義：</strong>{dod}</div>' if dod else ""
        note_html = f'<p class="task-note">{note}</p>' if note else ""
        cards.append(
            f'<label class="task-item{done_cls}" data-task-id="{tid}"{note_path_attr}{top3_attr}>'
            f'<input type="checkbox" class="task-cb" data-task-id="{tid}"{checked_attr} />'
            f'<div class="task-body">'
            f'<div class="task-top"><span class="task-title">{title}</span><div class="tags">{"".join(tags)}{link_html}</div></div>'
            f"{dod_html}"
            f"{note_html}"
            f"</div></label>"
        )
    return "\n".join(cards)


def _render_top3_focus(tasks_obj: dict[str, Any], top3_ids: set[str]) -> str:
    """Render pinned Top 3 focus card for daily core priorities and busy-day fallback."""
    picked: list[tuple[str, dict[str, Any], str]] = []
    for key, _, css_cls, _ in PRIORITY_GROUPS:
        for idx, item in enumerate(tasks_obj.get(key) or []):
            raw_id = str(item.get("id") or f"{key}-{idx}")
            if bool(item.get("top3")) or (raw_id in top3_ids):
                picked.append((css_cls, item, raw_id))
            if len(picked) >= 3:
                break
        if len(picked) >= 3:
            break
    if not picked:
        return ""

    rows = []
    for css_cls, item, raw_id in picked:
        tid = _esc(raw_id)
        title = _esc(item.get("title", "未命名任務"))
        dod = _esc(item.get("dod", ""))
        pre_done = bool(item.get("done"))
        done_cls = " done" if pre_done else ""
        checked_attr = " checked" if pre_done else ""
        prio_lbl = _esc(css_cls.upper())
        dod_html = f'<div class="task-dod"><strong>完成定義：</strong>{dod}</div>' if dod else ""
        rows.append(
            f'<label class="top3-item{done_cls}" data-task-id="{tid}">'
            f'<input type="checkbox" class="task-cb top3-cb" data-task-id="{tid}"{checked_attr} />'
            f'<div class="task-body">'
            f'<div class="task-top"><span class="task-title">{title}</span><span class="badge top3">{prio_lbl}</span></div>'
            f"{dod_html}"
            f"</div></label>"
        )
    return (
        '<section class="card top3-card">'
        '<div class="sec-head"><h2>今日核心 3 件事（Top 3）</h2>'
        f'<span class="sec-sub">忙日保底目標與明確完成定義（{len(picked)}）</span></div>'
        f'<div class="task-list">{"".join(rows)}</div>'
        "</section>"
    )


def _calc_yesterday_completion(vault_dir: Path | None, date_str: str) -> dict[str, Any] | None:
    """Read the most recent prior-day summary note (< date_str) in 00-Dashboard/ and compute completion rate."""
    if vault_dir is None or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        return None
    dash_dir = vault_dir / "00-Dashboard"
    if not dash_dir.is_dir():
        return None

    candidates: list[tuple[str, Path]] = []
    for path in dash_dir.iterdir():
        if not path.is_file():
            continue
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-開工摘要\.md", path.name)
        if m and m.group(1) < date_str:
            candidates.append((m.group(1), path))
    if not candidates:
        return None

    prev_date, prev_path = max(candidates, key=lambda pair: pair[0])
    text = prev_path.read_text(encoding="utf-8")
    marks = re.findall(r"^[*-] \[([ xX])\] ", text, flags=re.MULTILINE)
    total = len(marks)
    done = sum(1 for mk in marks if mk.lower() == "x")
    rate = round(done * 100 / total) if total > 0 else None
    return {"date": prev_date, "done": done, "total": total, "rate": rate}


def _render_gmail_actions(actions: list[dict[str, Any]]) -> str:
    if not actions:
        return '<div class="empty">近期無待回覆重要郵件</div>'
    blocks = []
    for act in actions:
        subj = _esc(act.get("subject", "無主旨"))
        sender = _esc(act.get("sender", ""))
        date_s = _esc(act.get("date", ""))
        summary = _esc(act.get("summary", ""))
        sug = _esc(act.get("suggested_action", ""))
        status = _esc(act.get("draft_status", "建議擬稿"))
        status_cls = "ok" if "已建" in str(act.get("draft_status", "")) else "warn"
        blocks.append(
            f'<div class="mail-card">'
            f'<div class="mail-head"><strong>{subj}</strong><span class="badge {status_cls}">{status}</span></div>'
            f'<div class="meta">寄件人：{sender} ｜ 時間：{date_s}</div>'
            f'<p class="mail-desc">{summary}</p>'
            f'<div class="mail-action"><strong>建議處理：</strong>{sug}</div>'
            f"</div>"
        )
    return "\n".join(blocks)


def _render_quick_messages(msgs: list[dict[str, Any]]) -> str:
    if not msgs:
        return '<div class="empty">今日無預擬待發短訊</div>'
    blocks = []
    for idx, msg in enumerate(msgs):
        target = _esc(msg.get("target", "對象未指定"))
        channel = _esc(msg.get("channel", "LINE / Email"))
        tone = _esc(msg.get("tone", ""))
        text = _esc(msg.get("text", ""))
        tone_html = f'<span class="badge">{tone}</span>' if tone else ""
        blocks.append(
            f'<div class="msg-card">'
            f'<div class="msg-head">'
            f'<div><strong>給 {target}</strong> <span class="badge">{channel}</span> {tone_html}</div>'
            f'<button type="button" class="copy-btn" data-msg-target="msg-{idx}">複製訊息</button>'
            f"</div>"
            f'<pre class="msg-text" id="msg-{idx}">{text}</pre>'
            f"</div>"
        )
    return "\n".join(blocks)


def render_html(data: dict[str, Any], vault_dir: Path | None = None) -> str:
    """Build complete single-file HTML string from kickoff JSON data."""
    raw_date = str(data.get("date", ""))
    date_str = _esc(raw_date)
    generated_at = _esc(data.get("generated_at", ""))
    events = data.get("calendar_events") or []
    tasks_obj = _normalize_tasks(data.get("tasks") or {})
    gmail_actions = data.get("gmail_actions") or []
    quick_messages = data.get("quick_messages") or []
    top3_ids = {str(x) for x in (data.get("top3_ids") or []) if str(x).strip()}

    y_stats = data.get("yesterday_stats")
    if y_stats is None:
        y_stats = _calc_yesterday_completion(vault_dir, raw_date)

    if isinstance(y_stats, dict) and isinstance(y_stats.get("rate"), (int, float)):
        y_rate = int(round(y_stats["rate"]))
        y_done = int(y_stats.get("done", 0))
        y_total = int(y_stats.get("total", 0))
        y_date_lbl = _esc(str(y_stats.get("date", ""))[5:] or "前日")
        y_cls = " ok" if y_rate >= 80 else (" p2" if y_rate < 50 else "")
        y_num_html = f"{y_rate}%"
        y_lbl_html = f"昨日完成率（{y_date_lbl}：{y_done}/{y_total}）"
    else:
        y_cls = ""
        y_num_html = "—"
        y_lbl_html = "昨日完成率（尚無紀錄）"

    counts = {k: len(tasks_obj.get(k) or []) for k, _, _, _ in PRIORITY_GROUPS}
    top3_html = _render_top3_focus(tasks_obj, top3_ids)
    sections_html = []
    for key, label, css_cls, subtitle in PRIORITY_GROUPS:
        items = tasks_obj.get(key) or []
        sections_html.append(
            f'<section class="card priority-section" data-priority="{css_cls}">'
            f'<div class="sec-head"><h2>{label}</h2><span class="sec-sub">{subtitle}（{len(items)}）</span></div>'
            f'<div class="task-list">{_render_task_items(items, key, top3_ids)}</div>'
            f"</section>"
        )

    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>每日開工儀表板 - {date_str}</title>
<style>
  :root {{
    --bg: #f4f6f8; --surface: #ffffff; --text: #1b2430; --muted: #5a6577;
    --border: #dfe4ea; --accent: #1d4ed8; --p1: #dc2626; --p2: #d97706;
    --p3: #0284c7; --p4: #475569; --ok: #15803d; --pre: #f8fafc;
  }}
  [data-theme="dark"] {{
    --bg: #0f172a; --surface: #1e293b; --text: #f1f5f9; --muted: #94a3b8;
    --border: #334155; --accent: #60a5fa; --p1: #f87171; --p2: #fbbf24;
    --p3: #38bdf8; --p4: #94a3b8; --ok: #4ade80; --pre: #0b1220;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Microsoft JhengHei", "Noto Sans TC", system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; }}
  .wrap {{ max-width: 1120px; margin: 0 auto; padding: 24px 16px 48px; }}
  header {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 18px; }}
  h1 {{ margin: 0; font-size: 1.5rem; }}
  .sub {{ color: var(--muted); font-size: 0.9rem; margin-top: 4px; }}
  .controls {{ display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }}
  button {{ cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--text); padding: 6px 12px; border-radius: 6px; font-size: 0.875rem; }}
  button.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin-bottom: 18px; }}
  .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; }}
  .kpi .num {{ font-size: 1.45rem; font-weight: 700; }}
  .kpi .lbl {{ font-size: 0.82rem; color: var(--muted); }}
  .kpi.p1 .num {{ color: var(--p1); }} .kpi.p2 .num {{ color: var(--p2); }} .kpi.p3 .num {{ color: var(--p3); }} .kpi.ok .num {{ color: var(--ok); }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 16px; margin-bottom: 16px; }}
  .sec-head {{ display: flex; justify-content: space-between; align-items: baseline; flex-wrap: wrap; gap: 8px; border-bottom: 1px solid var(--border); padding-bottom: 8px; margin-bottom: 12px; }}
  .sec-head h2 {{ margin: 0; font-size: 1.1rem; }}
  .sec-sub, .meta {{ color: var(--muted); font-size: 0.84rem; }}
  .top3-card {{ border-left: 4px solid var(--accent); }}
  .priority-section[data-priority="p1"] {{ border-left: 4px solid var(--p1); }}
  .priority-section[data-priority="p2"] {{ border-left: 4px solid var(--p2); }}
  .priority-section[data-priority="p3"] {{ border-left: 4px solid var(--p3); }}
  .priority-section[data-priority="p4"] {{ border-left: 4px solid var(--p4); }}
  .task-item, .top3-item {{ display: flex; gap: 10px; align-items: flex-start; padding: 10px; border: 1px solid var(--border); border-radius: 8px; margin-bottom: 8px; }}
  .task-item.done, .top3-item.done {{ opacity: 0.55; }}
  .task-item.done .task-title, .top3-item.done .task-title {{ text-decoration: line-through; }}
  .task-cb {{ margin-top: 4px; width: 16px; height: 16px; flex-shrink: 0; }}
  .task-body {{ flex: 1; min-width: 0; }}
  .task-top {{ display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; align-items: center; }}
  .task-title {{ font-weight: 600; }}
  .task-dod {{ margin-top: 5px; font-size: 0.85rem; color: var(--text); background: var(--pre); border-left: 3px solid var(--accent); padding: 4px 8px; border-radius: 4px; }}
  .task-note {{ margin: 6px 0 0; font-size: 0.9rem; color: var(--muted); }}
  .tags {{ display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }}
  .badge {{ font-size: 0.76rem; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--border); background: var(--pre); }}
  .badge.warn {{ border-color: var(--p1); color: var(--p1); }}
  .badge.wait {{ border-color: var(--p2); color: var(--p2); }}
  .badge.ok {{ border-color: var(--ok); color: var(--ok); }}
  .badge.cal, .badge.top3 {{ border-color: var(--accent); color: var(--accent); font-weight: 600; }}
  .ext-link {{ font-size: 0.8rem; color: var(--accent); text-decoration: none; }}
  .event-row {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; padding: 8px 0; border-bottom: 1px dashed var(--border); }}
  .event-row:last-child {{ border-bottom: none; }}
  .ev-date {{ font-weight: 600; min-width: 145px; }}
  .mail-card, .msg-card {{ border: 1px solid var(--border); border-radius: 8px; padding: 12px; margin-bottom: 10px; }}
  .mail-head, .msg-head {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }}
  .mail-desc {{ margin: 6px 0; font-size: 0.9rem; }}
  .mail-action {{ font-size: 0.88rem; background: var(--pre); padding: 8px 10px; border-radius: 6px; }}
  .msg-text {{ margin: 8px 0 0; padding: 10px; background: var(--pre); border: 1px solid var(--border); border-radius: 6px; white-space: pre-wrap; font-family: inherit; font-size: 0.9rem; }}
  .empty {{ color: var(--muted); font-size: 0.9rem; padding: 6px 0; }}
  .hidden {{ display: none !important; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>每日開工儀表板（{date_str}）</h1>
      <div class="sub">產出時間：{generated_at} ｜ 來源：Google Calendar、Gmail（已排除財務與驗證碼）、Obsidian</div>
    </div>
    <div class="controls">
      <button type="button" class="filter-btn active" data-filter="all">全部</button>
      <button type="button" class="filter-btn" data-filter="top3">今日 Top 3（保底）</button>
      <button type="button" class="filter-btn" data-filter="p1">P1 今日截止</button>
      <button type="button" class="filter-btn" data-filter="p2">P2 等待超時</button>
      <button type="button" class="filter-btn" data-filter="p3">P3 三分鐘急件</button>
      <button type="button" class="filter-btn" data-filter="p4">P4 常規待辦</button>
      <button type="button" id="theme-toggle">深色／淺色</button>
      <button type="button" id="save-state-btn" style="background: var(--ok); color: #fff; border-color: var(--ok);">儲存狀態</button>
    </div>
  </header>

  <div class="kpis">
    <div class="kpi{y_cls}"><div class="num">{y_num_html}</div><div class="lbl">{y_lbl_html}</div></div>
    <div class="kpi"><div class="num">{len(events)}</div><div class="lbl">近期行程</div></div>
    <div class="kpi p1"><div class="num">{counts["p1_due_today"]}</div><div class="lbl">P1 今日截止</div></div>
    <div class="kpi p2"><div class="num">{counts["p2_waiting_overdue"]}</div><div class="lbl">P2 等待他人回覆</div></div>
    <div class="kpi p3"><div class="num">{counts["p3_quick_3min"]}</div><div class="lbl">P3 三分鐘急件</div></div>
    <div class="kpi"><div class="num">{counts["p4_normal"]}</div><div class="lbl">P4 常規待辦</div></div>
  </div>

  {top3_html}

  <section class="card">
    <div class="sec-head"><h2>近期行事曆（Google Calendar）</h2><span class="sec-sub">今日與未來七日工作排程（{len(events)} 筆）</span></div>
    {_render_events(events)}
  </section>

  {"".join(sections_html)}

  <section class="card">
    <div class="sec-head"><h2>Gmail 待處理與建議回覆</h2><span class="sec-sub">僅建草稿或提供大綱，絕不自動寄信（{len(gmail_actions)} 筆）</span></div>
    {_render_gmail_actions(gmail_actions)}
  </section>

  <section class="card">
    <div class="sec-head"><h2>一鍵複製待發短訊</h2><span class="sec-sub">依對象語氣預擬，點擊即複製（{len(quick_messages)} 則）</span></div>
    {_render_quick_messages(quick_messages)}
  </section>
</div>

<script>
(() => {{
  const storeKey = "kickoff_checked_{date_str}";
  const saved = JSON.parse(localStorage.getItem(storeKey) || "{{}}");
  function syncTask(id, checked) {{
    document.querySelectorAll(".task-cb").forEach((el) => {{
      if (el.dataset.taskId === id) {{
        el.checked = checked;
        const row = el.closest(".task-item, .top3-item");
        if (row) row.classList.toggle("done", checked);
      }}
    }});
  }}
  document.querySelectorAll(".task-cb").forEach((cb) => {{
    const id = cb.dataset.taskId;
    const initial = Object.prototype.hasOwnProperty.call(saved, id) ? Boolean(saved[id]) : cb.checked;
    syncTask(id, initial);
    cb.addEventListener("change", () => {{
      saved[id] = cb.checked;
      syncTask(id, cb.checked);
      localStorage.setItem(storeKey, JSON.stringify(saved));
    }});
  }});

  document.querySelectorAll(".filter-btn").forEach((btn) => {{
    btn.addEventListener("click", () => {{
      document.querySelectorAll(".filter-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const f = btn.dataset.filter;
      document.querySelectorAll(".priority-section").forEach((sec) => {{
        const items = sec.querySelectorAll(".task-item");
        if (f === "top3") {{
          let visibleCount = 0;
          items.forEach((it) => {{
            const isTop3 = it.dataset.top3 === "true";
            it.classList.toggle("hidden", !isTop3);
            if (isTop3) visibleCount += 1;
          }});
          sec.classList.toggle("hidden", visibleCount === 0);
        }} else {{
          items.forEach((it) => it.classList.remove("hidden"));
          sec.classList.toggle("hidden", f !== "all" && sec.dataset.priority !== f);
        }}
      }});
    }});
  }});

  const root = document.documentElement;
  if (localStorage.getItem("kickoff_theme") === "dark") root.setAttribute("data-theme", "dark");
  document.getElementById("theme-toggle").addEventListener("click", () => {{
    const next = root.getAttribute("data-theme") === "dark" ? "" : "dark";
    if (next) root.setAttribute("data-theme", next); else root.removeAttribute("data-theme");
    localStorage.setItem("kickoff_theme", next || "light");
  }});

  document.querySelectorAll(".copy-btn").forEach((btn) => {{
    btn.addEventListener("click", async () => {{
      const el = document.getElementById(btn.dataset.msgTarget);
      if (!el) return;
      const txt = el.textContent || "";
      try {{
        await navigator.clipboard.writeText(txt);
      }} catch (_) {{
        const ta = document.createElement("textarea");
        ta.value = txt;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }}
      const old = btn.textContent;
      btn.textContent = "已複製";
      setTimeout(() => {{ btn.textContent = old; }}, 1500);
    }});
  }});

  const saveBtn = document.getElementById("save-state-btn");
  saveBtn.addEventListener("click", async () => {{
    const items = Array.from(document.querySelectorAll(".priority-section .task-item")).map((el) => ({{
      id: el.dataset.taskId || "",
      title: (el.querySelector(".task-title")?.textContent || "").trim(),
      done: Boolean(el.querySelector(".task-cb")?.checked),
      note_path: el.dataset.notePath || "",
    }}));
    const payload = {{ date: "{date_str}", items }};
    const orig = saveBtn.textContent;
    saveBtn.disabled = true;
    saveBtn.textContent = "儲存中...";
    try {{
      const resp = await fetch("http://127.0.0.1:8765/save-state", {{
        method: "POST",
        headers: {{ "Content-Type": "application/json" }},
        body: JSON.stringify(payload),
      }});
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const res = await resp.json();
      const unmatched = Array.isArray(res.unmatched_titles) ? res.unmatched_titles : [];
      if (unmatched.length > 0) {{
        console.warn("Obsidian 摘要未匹配項目：", unmatched);
        saveBtn.textContent = `已寫回（未匹配 ${{unmatched.length}} 項）`;
      }} else {{
        const noteSuffix = res.notes_updated ? `、更新 ${{res.notes_updated}} 則筆記` : "";
        saveBtn.textContent = `已寫回 Obsidian（完成 ${{res.done_count || 0}}${{noteSuffix}}）`;
      }}
    }} catch (_) {{
      const doneLines = items.filter((i) => i.done).map((i) => `- [x] ${{i.title}}`);
      const summary = `已完成項目（{date_str}）：\\n` + (doneLines.length ? doneLines.join("\\n") : "- （目前尚無勾選完成項目）");
      try {{ await navigator.clipboard.writeText(summary); }} catch (_e) {{}}
      saveBtn.textContent = "已複製完成清單";
    }}
    setTimeout(() => {{ saveBtn.textContent = orig; saveBtn.disabled = false; }}, 2200);
  }});
}})();
</script>
</body>
</html>
"""


def _pick_vault_from_args(args: list[Any]) -> Path | None:
    """Pick Obsidian vault directory from MCP server args (supports direct path or npx flags)."""
    candidates = [a.strip() for a in args if isinstance(a, str) and a.strip()]
    for arg in reversed(candidates):
        if arg.startswith(("-", "@")):
            continue
        p = Path(arg)
        if p.is_dir():
            return p
    script_exts = (".js", ".mjs", ".cjs", ".py", ".cmd", ".bat", ".exe")
    for arg in reversed(candidates):
        if arg.startswith(("-", "@")) or arg.lower().endswith(script_exts):
            continue
        return Path(arg)
    return None


def _resolve_vault_path(cli_vault: str | None = None) -> Path:
    """Resolve Obsidian vault path from CLI arg or %USERPROFILE%/.gemini/config/mcp_config.json."""
    if cli_vault:
        return Path(cli_vault)
    cfg = Path.home() / ".gemini" / "config" / "mcp_config.json"
    args: list[Any] = []
    if cfg.exists():
        data = json.loads(cfg.read_text(encoding="utf-8"))
        args = data.get("mcpServers", {}).get("obsidian", {}).get("args", [])
        picked = _pick_vault_from_args(args)
        if picked is not None:
            return picked
    raise FileNotFoundError(f"Cannot resolve Obsidian vault path from mcp_config args={args!r}; pass --vault explicitly.")


def _update_linked_note(vault_dir: Path, note_path: str, is_done: bool) -> bool:
    """Update frontmatter status for a linked note under 01-Tasks/ or 02-Waiting-For/."""
    raw = note_path.strip()
    if not raw:
        return False
    rel = Path(raw)
    if rel.is_absolute() or ".." in rel.parts:
        return False
    vault_root = vault_dir.resolve()
    target = (vault_root / rel).resolve()
    if not target.is_relative_to(vault_root):
        return False
    rel_resolved = target.relative_to(vault_root)
    if len(rel_resolved.parts) < 2:
        return False
    top_folder = rel_resolved.parts[0]
    if top_folder not in ("01-Tasks", "02-Waiting-For"):
        return False
    if target.suffix.lower() != ".md" or target.name == "_TEMPLATE.md" or not target.is_file():
        return False

    # shortcut: unchecking resets status to folder default (todo/waiting), not prior custom status like active
    new_status = "done" if is_done else ("todo" if top_folder == "01-Tasks" else "waiting")
    content = target.read_text(encoding="utf-8")
    fm_match = re.match(r"^(---\r?\n)(.*?)(\r?\n---\r?\n?)", content, flags=re.DOTALL)
    if not fm_match:
        return False
    fm_body = fm_match.group(2)
    status_re = re.compile(r"^(status\s*:\s*).*$", flags=re.MULTILINE)
    new_fm_body, count = status_re.subn(lambda m: f"{m.group(1)}{new_status}", fm_body, count=1)
    if count == 0:
        sep = "\r\n" if "\r\n" in fm_match.group(1) else "\n"
        new_fm_body = f"{fm_body}{sep}status: {new_status}" if fm_body else f"status: {new_status}"
    new_content = fm_match.group(1) + new_fm_body + fm_match.group(3) + content[fm_match.end():]
    if new_content == content:
        return False
    target.write_text(new_content, encoding="utf-8")
    return True


def _update_obsidian_summary(vault_dir: Path, date_str: str, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Update checkbox states in Obsidian 00-Dashboard/<date>-開工摘要.md and linked task notes."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        raise ValueError(f"Invalid date format: {date_str}")
    note_path = vault_dir / "00-Dashboard" / f"{date_str}-開工摘要.md"
    if not note_path.exists():
        raise FileNotFoundError(f"Obsidian summary note not found: {note_path}")

    text = note_path.read_text(encoding="utf-8")
    done_count = 0
    matched_count = 0
    notes_updated = 0
    unmatched_titles: list[str] = []

    for item in items:
        title = str(item.get("title", "")).strip()
        if not title:
            continue
        is_done = bool(item.get("done"))
        if is_done:
            done_count += 1
        mark = "x" if is_done else " "
        pattern = re.compile(rf"^([*-] \[)[ xX](\] \*\*){re.escape(title)}(\*\*.*)$", re.MULTILINE)
        text, n_sub = pattern.subn(lambda m: f"{m.group(1)}{mark}{m.group(2)}{title}{m.group(3)}", text)
        if n_sub > 0:
            matched_count += 1
        else:
            unmatched_titles.append(title)

        linked = str(item.get("note_path", "")).strip()
        if linked and _update_linked_note(vault_dir, linked, is_done):
            notes_updated += 1

    note_path.write_text(text, encoding="utf-8")
    return {
        "ok": True,
        "done_count": done_count,
        "matched_count": matched_count,
        "unmatched_titles": unmatched_titles,
        "notes_updated": notes_updated,
        "note_path": str(note_path),
    }


def _allowed_origin(origin: str | None, port: int) -> str | None:
    """Allow localhost/127.0.0.1 on the configured port plus 'null' for double-clicked file:/// HTML."""
    if not origin:
        return None
    allowed = {"null", f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    return origin if origin in allowed else None


def _is_same_service_running(port: int) -> bool:
    """Check whether our own kickoff sync server is already listening on the given port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                return bool(payload.get("ok"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False
    return False


def _serve_dashboard(html_path: Path, vault_dir: Path, port: int) -> None:
    """Serve dashboard HTML, /health, and /save-state endpoint on localhost with Origin validation."""

    class Handler(BaseHTTPRequestHandler):
        def _cors(self) -> None:
            origin = self.headers.get("Origin")
            allowed = _allowed_origin(origin, port)
            if allowed:
                self.send_header("Access-Control-Allow-Origin", allowed)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

        def do_OPTIONS(self) -> None:
            origin = self.headers.get("Origin")
            if origin and not _allowed_origin(origin, port):
                self.send_error(403, "Origin not allowed")
                return
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:
            if self.path == "/health":
                out = json.dumps(
                    {"ok": True, "pid": os.getpid(), "vault": str(vault_dir), "port": port},
                    ensure_ascii=False,
                ).encode("utf-8")
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(out)
                return
            if self.path in ("/", "/kickoff-dashboard.html"):
                body = html_path.read_bytes()
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(404)

        def do_POST(self) -> None:
            if self.path != "/save-state":
                self.send_error(404)
                return
            origin = self.headers.get("Origin")
            if origin and not _allowed_origin(origin, port):
                self.send_error(403, "Origin not allowed")
                return
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            result = _update_obsidian_summary(vault_dir, payload.get("date", ""), payload.get("items", []))
            out = json.dumps(result, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    class _ExclusiveHTTPServer(ThreadingHTTPServer):
        # On Windows, SO_REUSEADDR (HTTPServer default) allows two processes to bind the same port.
        allow_reuse_address = False

    if _is_same_service_running(port):
        print(f"ALREADY_RUNNING: http://127.0.0.1:{port}", flush=True)
        return

    try:
        server = _ExclusiveHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        if _is_same_service_running(port):
            print(f"ALREADY_RUNNING: http://127.0.0.1:{port}", flush=True)
            return
        raise
    print(f"SERVING: http://127.0.0.1:{port} -> Obsidian Vault: {vault_dir} (PID {os.getpid()})", flush=True)
    server.serve_forever()


def _run_self_test() -> None:
    """Verify HTML rendering, XSS escaping, Direction 1 Top3/DoD/completion, vault resolution, CORS, and writeback."""
    sample = {
        "date": "2026-12-04",
        "generated_at": "2026-12-04 11:20",
        "calendar_events": [
            {"date": "2026-12-04", "time": "14:00", "title": "<script>alert(1)</script>會議", "calendar": "Work"}
        ],
        "tasks": {
            "p1_due_today": [
                {
                    "id": "t1",
                    "title": "今日截止任務",
                    "source": "Gmail",
                    "due": "2026-12-04",
                    "link": "javascript:alert(1)",
                    "note_path": "01-Tasks/t1.md",
                    "top3": True,
                    "dod": "<script>x</script>於今日 17:00 前送出表單並截圖留存",
                    "done": True,
                }
            ],
            "p2_waiting_overdue": [],
            "p3_quick_3min": [{"id": "t3", "title": "快速確認", "source": "Obsidian", "link": "https://example.com"}],
            "p4_normal": [],
        },
        "gmail_actions": [{"subject": "測試主旨", "sender": "user@example.com", "date": "2026-12-04", "summary": "摘要", "suggested_action": "建議回覆", "draft_status": "建議擬稿"}],
        "quick_messages": [{"target": "主任", "channel": "LINE", "tone": "1對1長官", "text": "主任好，測試訊息"}],
    }
    out = render_html(sample)
    assert "<!DOCTYPE html>" in out
    assert 'id="save-state-btn"' in out
    assert 'data-note-path="01-Tasks/t1.md"' in out
    assert 'data-top3="true"' in out
    assert 'class="card top3-card"' in out
    assert 'data-filter="top3"' in out
    assert 'document.querySelectorAll(".priority-section .task-item")' in out
    assert 'class="task-item done" data-task-id="t1"' in out
    assert 'data-task-id="t1" checked' in out
    assert "<script>alert(1)</script>" not in out
    assert "<script>x</script>" not in out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in out
    assert "&lt;script&gt;x&lt;/script&gt;於今日 17:00 前送出表單並截圖留存" in out
    assert "javascript:alert(1)" not in out
    assert "https://example.com" in out
    assert "目前沒有此優先級項目" in out

    alias_out = render_html({
        "date": "2026-12-16",
        "generated_at": "2026-12-16 08:00",
        "tasks": {"p4_routine": [{"id": "t4", "title": "常規任務別名測試", "source": "Gmail"}]},
    })
    assert "常規任務別名測試" in alias_out
    assert '<div class="num">1</div><div class="lbl">P4 常規待辦</div>' in alias_out

    # CORS whitelist assertions
    assert _allowed_origin("null", 8765) == "null"
    assert _allowed_origin("http://127.0.0.1:8765", 8765) == "http://127.0.0.1:8765"
    assert _allowed_origin("http://localhost:8765", 8765) == "http://localhost:8765"
    assert _allowed_origin("https://evil.example", 8765) is None
    assert _allowed_origin("http://127.0.0.1:9999", 8765) is None

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        # Vault args resolution assertions (direct path & npx pattern)
        assert _pick_vault_from_args([str(tmp_path)]) == tmp_path
        assert _pick_vault_from_args(["-y", "@bitbonsai/mcpvault", str(tmp_path)]) == tmp_path
        assert _pick_vault_from_args(["-y", "@bitbonsai/mcpvault"]) is None

        dash = tmp_path / "00-Dashboard"
        tasks_dir = tmp_path / "01-Tasks"
        wait_dir = tmp_path / "02-Waiting-For"
        dash.mkdir()
        tasks_dir.mkdir()
        wait_dir.mkdir()

        note = dash / "2026-12-04-開工摘要.md"
        note.write_text(
            "## 今日核心 3 件事（Top 3）\n1. **今日截止任務**：完成定義\n\n"
            "* [ ] **今日截止任務**：說明\n- [ ] **快速確認 \\1**：細節\n- [x] **已結案項**：ok\n",
            encoding="utf-8",
        )
        # Same-day summary must be ignored when computing yesterday completion for 2026-12-07
        today_note = dash / "2026-12-07-開工摘要.md"
        today_note.write_text("* [ ] **今日事項**：尚未完成\n", encoding="utf-8")

        t_note = tasks_dir / "t1.md"
        t_note.write_text("---\ntype: task\nstatus: todo\n---\n# t1\n", encoding="utf-8")
        w_note = wait_dir / "w1.md"
        w_note.write_text("---\ntype: waiting\nstatus: waiting\n---\n# w1\n", encoding="utf-8")
        tpl_note = tasks_dir / "_TEMPLATE.md"
        tpl_note.write_text("---\ntype: task\nstatus: todo\n---\n# tpl\n", encoding="utf-8")

        res = _update_obsidian_summary(
            tmp_path,
            "2026-12-04",
            [
                {"title": "今日截止任務", "done": True, "note_path": "01-Tasks/t1.md"},
                {"title": "快速確認 \\1", "done": False, "note_path": "02-Waiting-For/w1.md"},
                {"title": "不存在的標題", "done": False, "note_path": "../escape.md"},
                {"title": "嘗試改範本", "done": True, "note_path": "01-Tasks/_TEMPLATE.md"},
            ],
        )
        assert res["done_count"] == 2
        assert res["matched_count"] == 2
        assert res["notes_updated"] == 1
        assert res["unmatched_titles"] == ["不存在的標題", "嘗試改範本"]
        updated = note.read_text(encoding="utf-8")
        assert "* [x] **今日截止任務**：說明" in updated
        assert "- [ ] **快速確認 \\1**：細節" in updated
        assert "status: done" in t_note.read_text(encoding="utf-8")
        assert "status: waiting" in w_note.read_text(encoding="utf-8")
        assert "status: todo" in tpl_note.read_text(encoding="utf-8")

        # Yesterday completion across weekend: 2026-12-07 reads 2026-12-04 (2 done / 3 checkboxes = 67%, ignores numbered list & 12-07)
        y_stats = _calc_yesterday_completion(tmp_path, "2026-12-07")
        assert y_stats == {"date": "2026-12-04", "done": 2, "total": 3, "rate": 67}, f"Unexpected y_stats: {y_stats}"
        rendered_with_vault = render_html({**sample, "date": "2026-12-07"}, vault_dir=tmp_path)
        assert "67%" in rendered_with_vault
        assert "昨日完成率（12-04：2/3）" in rendered_with_vault

        # Uncheck restores folder defaults
        res2 = _update_obsidian_summary(
            tmp_path,
            "2026-12-04",
            [
                {"title": "今日截止任務", "done": False, "note_path": "01-Tasks/t1.md"},
            ],
        )
        assert res2["notes_updated"] == 1
        assert "status: todo" in t_note.read_text(encoding="utf-8")

    print("SELF-TEST PASSED")


def main() -> int:
    parser = argparse.ArgumentParser(description="Render kickoff dashboard HTML from JSON.")
    parser.add_argument("--input", help="Input JSON file path")
    parser.add_argument("--output", help="Output HTML file path")
    parser.add_argument("--serve", action="store_true", help="Serve local /save-state sync for Obsidian")
    parser.add_argument("--port", type=int, default=8765, help="Local sync server port (default: 8765)")
    parser.add_argument("--vault", help="Override Obsidian vault path")
    parser.add_argument("--self-test", action="store_true", help="Run built-in assertions")
    args = parser.parse_args()

    if args.self_test:
        _run_self_test()
        return 0
    if not args.input and not args.serve:
        parser.error("Provide --input, --serve, or --self-test.")

    vault_dir: Path | None = None
    if args.serve or not args.output:
        vault_dir = _resolve_vault_path(args.vault)
    else:
        try:
            vault_dir = _resolve_vault_path(args.vault)
        except FileNotFoundError:
            vault_dir = None
    out_path = Path(args.output) if args.output else (vault_dir / "00-Dashboard" / "kickoff-dashboard.html")

    if args.input:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(render_html(data, vault_dir=vault_dir), encoding="utf-8")
        print(f"WROTE: {out_path}")

    if args.serve:
        _serve_dashboard(out_path, vault_dir, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
