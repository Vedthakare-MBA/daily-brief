"""Send the brief to Telegram: chart photo + one message per section (HTML formatting)."""
from __future__ import annotations

import html
import os
import time
from pathlib import Path

import requests

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 3900  # Telegram max is 4096 chars per message


def _e(text) -> str:
    return html.escape(str(text or ""), quote=False)


def _call(token, method, **kwargs):
    for attempt in range(4):
        try:
            if "files" in kwargs:  # rewind uploaded files before each retry
                for f in kwargs["files"].values():
                    f.seek(0)
            r = requests.post(API.format(token=token, method=method), timeout=60, **kwargs)
            break
        except requests.RequestException as exc:
            if attempt == 3:
                raise
            print(f"  telegram {method}: network error ({exc}), retrying")
            time.sleep(5 * (attempt + 1))
    data = r.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method}: {data.get('description')}")
    return data["result"]


def chat_id(token: str) -> str:
    cid = os.environ.get("TELEGRAM_CHAT_ID")
    if cid:
        return cid
    # Fallback: whoever last messaged the bot (works if you sent /start in the last 24h)
    me = _call(token, "getMe")
    print(f"Telegram token belongs to bot @{me.get('username')} ({me.get('first_name')})")
    hook = _call(token, "getWebhookInfo")
    if hook.get("url"):
        print("  webhook was set (it hides messages from the bot); removing it")
        _call(token, "deleteWebhook")
    updates = _call(token, "getUpdates")
    print(f"  messages waiting for the bot: {len(updates)}")
    for u in reversed(updates):
        msg = u.get("message") or u.get("edited_message") or {}
        if msg.get("chat", {}).get("id"):
            cid = str(msg["chat"]["id"])
            print(f"Telegram chat id found: {cid} (add it as the TELEGRAM_CHAT_ID secret to make this permanent)")
            return cid
    raise RuntimeError(f"No chat found. Open @{me.get('username')} in Telegram (t.me/{me.get('username')}), "
                       "press Start or send 'hi', then run again.")


def build_messages(b: dict, sources: dict, archive_url: str | None, date_long: str, fallback=None) -> list[str]:
    def src(ids):
        links = [f'<a href="{_e(sources[i]["url"])}">{_e(sources[i]["source"])}</a>' for i in (ids or []) if i in sources]
        return f"\n<i>↗ {' · '.join(links)}</i>" if links else ""

    msgs = []
    head = f"<b>📰 THE DAILY BRIEF · {_e(date_long)}</b>\n\n<b>{_e(b.get('headline_of_the_day'))}</b>"
    if (b.get("markets") or {}).get("commentary"):
        head += f"\n\n<b>📈 Markets</b>\n{_e(b['markets']['commentary'])}{src(b['markets'].get('source_ids'))}"
    if archive_url:
        head += f'\n\n<a href="{_e(archive_url)}">Open the formatted version</a>'
    msgs.append(head)

    for key, label, extra, extra_label in (
        ("india_economy", "🇮🇳 India & the Economy", "why_it_matters", "Why it matters"),
        ("geopolitics", "🌍 Geopolitics", "india_angle", "India angle"),
        ("business", "🏢 Business & Brands", "management_lens", "Concept"),
    ):
        if b.get(key):
            parts = [f"<b>{_e(label)}</b>"]
            for s in b[key]:
                t = f"\n<b>▪ {_e(s.get('title'))}</b>\n{_e(s.get('summary'))}"
                if s.get(extra):
                    t += f"\n<blockquote><b>{extra_label}:</b> {_e(s[extra])}</blockquote>"
                parts.append(t + src(s.get("source_ids")))
            msgs.append("\n".join(parts))

    c = b.get("concept_deep") or {}
    if c:
        t = [f"<b>💡 CONCEPT CORNER</b>\n\n<b>{_e(c.get('name'))}</b> · <i>{_e(c.get('area'))}</i>",
             f"<i>{_e(c.get('definition'))}</i>", "", _e(c.get("how_it_works"))]
        t += [f"{i}. {_e(st)}" for i, st in enumerate(c.get("framework_steps") or [], 1)]
        if c.get("indian_example"):
            t.append(f"\n<b>Indian example:</b> {_e(c['indian_example'])}")
        if c.get("interview_question"):
            t.append(f"\n<b>❓ Interview question:</b> {_e(c['interview_question'])}"
                     f"\n<tg-spoiler>{_e(c.get('answer_hint'))}</tg-spoiler>")
        for q in b.get("concepts_quick") or []:
            t.append(f"\n<b>{_e(q.get('name'))}</b> · <i>{_e(q.get('area'))}</i>\n{_e(q.get('one_liner'))} "
                     f"<i>e.g. {_e(q.get('example'))}</i>")
        msgs.append("\n".join(t))

    g = b.get("gd_topic") or {}
    if g:
        t = [f"<b>🗣 GD TOPIC</b>\n\n<b>“{_e(g.get('topic'))}”</b>", _e(g.get("context")), "\n<b>✅ For</b>"]
        t += [f"• {_e(p)}" for p in g.get("points_for") or []]
        t += ["\n<b>❌ Against</b>"] + [f"• {_e(p)}" for p in g.get("points_against") or []]
        if g.get("data_points"):
            t.append(f"\n<b>Data to quote:</b> {_e(' · '.join(g['data_points']))}")
        if g.get("way_forward"):
            t.append(f"\n<b>Way forward:</b> {_e(g['way_forward'])}")
        msgs.append("\n".join(t))

    t = []
    cp = b.get("case_practice") or {}
    if cp:
        t += [f"<b>🧩 CASE PRACTICE</b> · <i>{_e(cp.get('type'))}</i>", f"<b>{_e(cp.get('prompt'))}</b>",
              "Hints: <tg-spoiler>" + _e(" | ".join(cp.get("hints") or [])) + "</tg-spoiler>"]
    j = b.get("jargon_of_the_day") or {}
    if j:
        t += [f"\n<b>📖 JARGON:</b> <b>{_e(j.get('term'))}</b>: {_e(j.get('meaning'))}",
              f"<i>“{_e(j.get('use_in_a_sentence'))}”</i>"]
    if t:
        msgs.append("\n".join(t))

    if b.get("quiz"):
        t = ["<b>✅ QUIZ</b> (tap the blurred text for answers)"]
        for n, q in enumerate(b["quiz"], 1):
            opts = "\n".join(f"   {'ABCD'[i]}) {_e(o)}" for i, o in enumerate(q.get("options", [])[:4]))
            ai = q.get("answer_index")
            ans = "ABCD"[ai] if isinstance(ai, int) and 0 <= ai < 4 else "?"
            t.append(f"\n<b>{n}. {_e(q.get('question'))}</b>\n{opts}\n<tg-spoiler>{ans}: {_e(q.get('explanation'))}</tg-spoiler>")
        msgs.append("\n".join(t))

    if fallback:
        lines = ["<b>Headlines</b> (AI summary unavailable today)"]
        lines += [f'• <a href="{_e(h["url"])}">{_e(h["title"])}</a>' for h in fallback]
        msgs.append("\n".join(lines))

    # split anything over the limit on line boundaries
    out = []
    for m in msgs:
        while len(m) > LIMIT:
            cut = m.rfind("\n", 0, LIMIT)
            cut = cut if cut > 0 else LIMIT
            out.append(m[:cut])
            m = m[cut:]
        out.append(m)
    return out


def send(messages: list[str], chart: Path | None = None) -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    cid = chat_id(token)
    if chart and chart.exists():
        with open(chart, "rb") as f:
            _call(token, "sendPhoto", data={"chat_id": cid}, files={"photo": f})
    for i, m in enumerate(messages):
        try:
            _call(token, "sendMessage", data={"chat_id": cid, "text": m, "parse_mode": "HTML",
                                              "disable_web_page_preview": "true",
                                              "disable_notification": "true" if i else "false"})
        except RuntimeError as exc:
            # If Telegram rejects the formatting, send it as plain text rather than lose the section
            print("  telegram html failed, retrying plain:", exc)
            plain = html.unescape(__import__("re").sub(r"<[^>]+>", "", m))
            _call(token, "sendMessage", data={"chat_id": cid, "text": plain, "disable_web_page_preview": "true"})
        time.sleep(0.5)
