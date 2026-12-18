"""Fetch and clean headlines from the RSS feeds in config/feeds.json."""
from __future__ import annotations

import html
import json
import re
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

import feedparser
import requests

ROOT = Path(__file__).resolve().parent.parent
UA = {"User-Agent": "Mozilla/5.0 (DailyBriefBot; +https://github.com)"}


def _clean(text: str, limit: int = 300) -> str:
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _published(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        t = entry.get(key)
        if t:
            return datetime(*t[:6], tzinfo=timezone.utc)
    return None


def _norm(title: str) -> str:
    title = re.sub(r"\s+-\s+[^-]+$", "", title)  # drop " - Source" suffix (Google News)
    return re.sub(r"[^a-z0-9 ]", "", title.lower())


def fetch_headlines() -> tuple[list[dict], list[str]]:
    """Return (items, errors). Each item: id, title, summary, source, section, url, published."""
    cfg = json.loads((ROOT / "config" / "feeds.json").read_text())
    cutoff = datetime.now(timezone.utc) - timedelta(hours=cfg.get("max_age_hours", 30))
    per_feed = cfg.get("max_items_per_feed", 15)

    items, errors, seen = [], [], []
    for feed in cfg["feeds"]:
        try:
            resp = requests.get(feed["url"], headers=UA, timeout=20)
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
        except Exception as exc:  # one broken feed must never stop the brief
            errors.append(f"{feed['name']}: {exc}")
            continue

        count = 0
        for entry in parsed.entries:
            if count >= per_feed:
                break
            title = _clean(entry.get("title", ""), 200)
            if not title:
                continue
            pub = _published(entry)
            if pub and pub < cutoff:
                continue
            key = _norm(title)
            if any(SequenceMatcher(None, key, s).ratio() > 0.85 for s in seen):
                continue
            seen.append(key)
            items.append({
                "title": title,
                "summary": _clean(entry.get("summary", "")),
                "source": feed["name"],
                "section": feed["section"],
                "url": entry.get("link", ""),
                "published": pub.isoformat() if pub else "",
            })
            count += 1

    for i, item in enumerate(items, 1):
        item["id"] = i
    return items, errors
