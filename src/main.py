"""Daily Brief: fetch -> summarise -> email -> archive.

Usage:
  python src/main.py              # full run (needs GEMINI_API_KEY, GMAIL_ADDRESS, GMAIL_APP_PASSWORD)
  python src/main.py --dry-run    # everything except sending the email
  python src/main.py --mock       # no network at all: renders data/sample_brief.json (for testing the design)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

IST = ZoneInfo("Asia/Kolkata")
DATA = ROOT / "data"
DOCS = ROOT / "docs"
HISTORY = DATA / "history.json"


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def concept_plan(today: datetime, history: dict) -> dict:
    cfg = json.loads((ROOT / "config" / "concepts.json").read_text())
    focus = cfg["focus_by_weekday"][str(today.weekday())]
    others = [a for a in cfg["all_areas"] if a != focus]
    start = today.timetuple().tm_yday % len(others)
    n = cfg.get("quick_concepts_per_day", 2)
    quick = [others[(start + i) % len(others)] for i in range(n)]
    return {"focus": focus, "quick_areas": quick, "avoid": history.get("concepts", [])[-250:]}


def week_digest(today: datetime) -> list[str]:
    lines = []
    for d in range(1, 7):
        day = (today - timedelta(days=d)).strftime("%Y-%m-%d")
        b = load_json(DATA / "briefs" / f"{day}.json", None)
        if not b:
            continue
        titles = [s.get("title", "") for k in ("india_economy", "geopolitics", "business") for s in b.get(k, [])]
        concepts = [b.get("concept_deep", {}).get("name", "")] + [q.get("name", "") for q in b.get("concepts_quick", [])]
        lines.append(f"{day}: {b.get('headline_of_the_day', '')} | stories: {'; '.join(titles)} | concepts: {', '.join(filter(None, concepts))}")
    return lines


def plain_text(b: dict, markets: list[dict]) -> str:
    out = [b.get("headline_of_the_day", ""), ""]
    for m in markets:
        out.append(f"{m['name']}: {m['value']} ({m['change_pct']:+.2f}%)")
    for key, label in (("india_economy", "INDIA"), ("geopolitics", "GEOPOLITICS"), ("business", "BUSINESS")):
        out += ["", label]
        out += [f"- {s.get('title')}: {s.get('summary')}" for s in b.get(key, [])]
    c = b.get("concept_deep") or {}
    if c:
        out += ["", f"CONCEPT: {c.get('name')} ({c.get('area')}): {c.get('definition')}"]
    g = b.get("gd_topic") or {}
    if g:
        out += ["", f"GD: {g.get('topic')}"]
    out += ["", "Open the HTML version for the full brief."]
    return "\n".join(out)


def markdown(b: dict, markets: list[dict], sources: dict, archive_url: str | None, fallback=None) -> str:
    def src(ids):
        links = [f"[{sources[i]['source']}]({sources[i]['url']})" for i in (ids or []) if i in sources]
        return f" <sub>{' · '.join(links)}</sub>" if links else ""

    md = [f"> **{b.get('headline_of_the_day', '')}**"]
    if archive_url:
        md.append(f"\n📰 [Open the full formatted brief]({archive_url})")
    if markets:
        md += ["\n## 📈 Markets", "| | Value | Change |", "|---|---:|---:|"]
        md += [f"| {m['name']} | {m['value']:,.2f} | {m['change_pct']:+.2f}% |" for m in markets]
    if (b.get("markets") or {}).get("commentary"):
        md.append("\n" + b["markets"]["commentary"] + src(b["markets"].get("source_ids")))
    for key, label, extra, extra_label in (
        ("india_economy", "🇮🇳 India & the Economy", "why_it_matters", "Why it matters"),
        ("geopolitics", "🌍 Geopolitics", "india_angle", "India angle"),
        ("business", "🏢 Business & Brands", "management_lens", "Concept"),
    ):
        if b.get(key):
            md.append(f"\n## {label}")
            for s in b[key]:
                md.append(f"\n**{s.get('title')}**  \n{s.get('summary')}" + src(s.get("source_ids")))
                if s.get(extra):
                    md.append(f"> **{extra_label}:** {s[extra]}")
    c = b.get("concept_deep") or {}
    if c:
        md += ["\n## 💡 Concept Corner", f"### {c.get('name')} · _{c.get('area')}_", f"_{c.get('definition')}_",
               "", c.get("how_it_works", "")]
        md += [f"{i}. {st}" for i, st in enumerate(c.get("framework_steps") or [], 1)]
        if c.get("indian_example"):
            md.append(f"\n**Indian example:** {c['indian_example']}")
        if c.get("interview_question"):
            md.append(f"\n> **Interview question:** {c['interview_question']}\n>\n> {c.get('answer_hint', '')}")
        for q in b.get("concepts_quick") or []:
            md.append(f"\n**{q.get('name')}** · _{q.get('area')}_: {q.get('one_liner')} e.g. {q.get('example')}")
    g = b.get("gd_topic") or {}
    if g:
        md += ["\n## 🗣️ GD Topic", f"**“{g.get('topic')}”**", "", g.get("context", ""), "", "**For**"]
        md += [f"- {p}" for p in g.get("points_for") or []]
        md += ["", "**Against**"] + [f"- {p}" for p in g.get("points_against") or []]
        if g.get("data_points"):
            md.append(f"\n**Data to quote:** {' · '.join(g['data_points'])}")
        if g.get("way_forward"):
            md.append(f"\n**Way forward:** {g['way_forward']}")
    cp = b.get("case_practice") or {}
    if cp:
        md += ["\n## 🧩 Case Practice", f"_{cp.get('type')}_: **{cp.get('prompt')}**",
               "<details><summary>Hints</summary>\n"] + [f"- {h}" for h in cp.get("hints") or []] + ["</details>"]
    j = b.get("jargon_of_the_day") or {}
    if j:
        md += ["\n## 📖 Jargon", f"**{j.get('term')}**: {j.get('meaning')}  \n_“{j.get('use_in_a_sentence')}”_"]
    if b.get("quiz"):
        md.append("\n## ✅ Quiz")
        for n, q in enumerate(b["quiz"], 1):
            opts = "  ".join(f"{'ABCD'[i]}) {o}" for i, o in enumerate(q.get("options", [])[:4]))
            ai = q.get("answer_index")
            ans = "ABCD"[ai] if isinstance(ai, int) and 0 <= ai < 4 else "?"
            md.append(f"\n**{n}. {q.get('question')}**  \n{opts}\n<details><summary>Answer</summary>{ans}: {q.get('explanation')}</details>")
    if fallback:
        md.append("\n## Headlines")
        md += [f"- [{h['title']}]({h['url']}) <sub>{h['source']}</sub>" for h in fallback]
    return "\n".join(md)


def render(env, b, markets, sources, today, is_sunday, notice=None, fallback=None, archive_link=None, chart_url=None):
    return env.get_template("brief.html").render(
        b=b, markets=markets, sources=sources, is_sunday=is_sunday, notice=notice,
        fallback_headlines=fallback, archive_link=archive_link, chart_url=chart_url,
        date_long=today.strftime("%A, %d %B %Y"),
    )


def rebuild_index(env):
    entries = []
    for f in sorted((DATA / "briefs").glob("*.json"), reverse=True):
        b = load_json(f, {})
        date = f.stem
        concepts = [b.get("concept_deep", {}).get("name", "")] + [q.get("name", "") for q in b.get("concepts_quick", [])]
        concepts = [c for c in concepts if c]
        gd = (b.get("gd_topic") or {}).get("topic", "")
        titles = [s.get("title", "") for k in ("india_economy", "geopolitics", "business") for s in b.get(k, [])]
        entries.append({
            "date": date,
            "date_long": datetime.strptime(date, "%Y-%m-%d").strftime("%a, %d %b %Y"),
            "headline": b.get("headline_of_the_day", "Daily Brief"),
            "concepts": concepts, "gd": gd,
            "search": " ".join([b.get("headline_of_the_day", ""), gd, *concepts, *titles]).lower(),
        })
    (DOCS / "index.html").write_text(env.get_template("index.html").render(entries=entries))


class _Redact:
    """Keep secrets out of the run log (it is committed to the repo)."""
    KEYS = ("GEMINI_API_KEY", "TELEGRAM_BOT_TOKEN", "GMAIL_APP_PASSWORD", "RESEND_API_KEY", "GITHUB_TOKEN")

    def __init__(self, stream):
        self.stream = stream
        self.secrets = [os.environ[k] for k in self.KEYS if len(os.environ.get(k, "")) > 6]

    def write(self, text):
        for s in self.secrets:
            text = text.replace(s, "***")
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()


def main():
    sys.stdout, sys.stderr = _Redact(sys.stdout), _Redact(sys.stderr)
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="don't send email")
    ap.add_argument("--mock", action="store_true", help="no network; render data/sample_brief.json")
    args = ap.parse_args()

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
    today = datetime.now(IST)
    date_key = today.strftime("%Y-%m-%d")
    is_sunday = today.weekday() == 6
    history = load_json(HISTORY, {"concepts": []})
    notice, fallback, chart = None, None, None

    if args.mock:
        sample = load_json(DATA / "sample_brief.json", {})
        b, markets, headlines = sample["brief"], sample["markets"], sample["headlines"]
        notice = "DESIGN PREVIEW: placeholder news and numbers, not real. The real brief is built from live feeds."
    else:
        from news import fetch_headlines
        from markets import fetch_markets, draw_chart
        from llm import build_prompt, generate_brief

        headlines, news_err = fetch_headlines()
        markets, series, mkt_err = fetch_markets()
        try:
            chart = draw_chart(series, DOCS / "charts" / f"{date_key}.png")
        except Exception as exc:
            chart = None
            mkt_err.append(f"chart: {exc}")
        print(f"Fetched {len(headlines)} headlines, {len(markets)} market rows")
        for e in news_err + mkt_err:
            print("  warn:", e)

        try:
            prompt = build_prompt(today.strftime("%A, %d %B %Y"), headlines[:140], markets,
                                  concept_plan(today, history), week_digest(today), is_sunday)
            b = generate_brief(prompt)
        except Exception as exc:
            print("AI summary failed:", exc)
            b = {"headline_of_the_day": "Today's headlines (AI summary unavailable)"}
            notice = "The AI summary failed today, so here are the raw headlines. The bot will try again tomorrow."
            fallback = headlines[:40]

    sources = {h["id"]: {"url": h["url"], "source": h["source"].split(" - ")[0]} for h in headlines}

    repo = os.environ.get("GITHUB_REPOSITORY", "")
    site = None
    if repo:
        owner, name = repo.split("/")
        site = f"https://{owner.lower()}.github.io/{name}"
    archive_url = f"{site}/briefs/{date_key}.html" if site and not fallback else None
    chart_abs = f"{site}/charts/{date_key}.png" if site and chart else None
    date_long = today.strftime("%A, %d %B %Y")

    html_email = render(env, b, markets, sources, today, is_sunday, notice, fallback, chart_url=chart_abs)
    out = ROOT / "out"
    out.mkdir(exist_ok=True)
    (out / "latest_email.html").write_text(html_email)
    subject = f"Daily Brief · {today.strftime('%d %b')} · {b.get('concept_deep', {}).get('name', 'Headlines')}"

    delivered, failed = [], []
    if args.dry_run or args.mock:
        print(f"[dry run] would send: {subject}  ->  out/latest_email.html")
    else:
        from mailer import send_email, post_issue
        import telegram

        if os.environ.get("TELEGRAM_BOT_TOKEN"):
            try:
                telegram.send(telegram.build_messages(b, sources, archive_url, date_long, fallback), chart)
                delivered.append("telegram")
            except Exception as exc:
                failed.append(f"telegram: {exc}")
                import traceback; traceback.print_exc()
        try:
            how = send_email(subject, html_email, plain_text(b, markets))
            if how:
                delivered.append(how)
        except Exception as exc:
            failed.append(f"email: {exc}")
        if not delivered:
            try:
                delivered.append(post_issue(subject, markdown(b, markets, sources, archive_url, fallback)))
            except Exception as exc:
                failed.append(f"github issue: {exc}")
        print("Delivered via:", ", ".join(delivered) or "NOTHING")
        for f in failed:
            print("  delivery error:", f)

    if args.mock:
        return

    # Archive (only real, successful briefs)
    if not fallback:
        b["_sources"] = {str(k): v for k, v in sources.items()}
        (DATA / "briefs").mkdir(parents=True, exist_ok=True)
        (DATA / "briefs" / f"{date_key}.json").write_text(json.dumps(b, indent=1, ensure_ascii=False))
        (DOCS / "briefs").mkdir(parents=True, exist_ok=True)
        (DOCS / "briefs" / f"{date_key}.html").write_text(
            render(env, b, markets, sources, today, is_sunday, archive_link="../index.html",
                   chart_url=f"../charts/{date_key}.png" if chart else None))
        names = [b.get("concept_deep", {}).get("name")] + [q.get("name") for q in b.get("concepts_quick", [])]
        history["concepts"] = history.get("concepts", []) + [n for n in names if n]
        HISTORY.write_text(json.dumps(history, indent=1, ensure_ascii=False))
        rebuild_index(env)
        print("Archived", date_key)

    if not args.dry_run and not args.mock and not delivered:
        sys.exit("Delivery failed on every channel")


if __name__ == "__main__":
    main()
