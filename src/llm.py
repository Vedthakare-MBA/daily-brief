"""Turn raw headlines + market data into the structured daily brief using Gemini (free tier)."""
from __future__ import annotations

import json
import os
import time

import requests

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Tried in order; if Google renames/retires one, the next is used. Override with GEMINI_MODEL.
DEFAULT_MODELS = ["gemini-flash-latest", "gemini-flash-lite-latest"]


def _available_models(key: str) -> list[str]:
    """Ask Google which Flash models this key can use right now (names change over time)."""
    try:
        r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200",
                         headers={"x-goog-api-key": key}, timeout=30)
        r.raise_for_status()
        names = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
    except Exception as exc:
        print(f"  gemini: could not list models ({exc})")
        return []
    flash = [n for n in names if "flash" in n and not any(x in n for x in ("image", "tts", "audio", "live", "embedding"))]
    # stable before preview, full before lite, newest version first
    def rank(n):
        ver = [int(x) for x in __import__("re").findall(r"(\d+(?:\.\d+)?)", n)[:1][0].split(".")] if any(c.isdigit() for c in n) else [0]
        return ("preview" in n or "exp" in n, "lite" in n, [-v for v in ver])
    return sorted(flash, key=rank)

SCHEMA_HINT = """
Return ONLY a JSON object with exactly these keys:
{
  "headline_of_the_day": "one sentence: the single most important story today and why",
  "india_economy": [ {"title": "", "summary": "2-3 sentences", "why_it_matters": "1-2 sentences", "source_ids": [int]} ],   // 3 items
  "markets": {"commentary": "4-6 sentences explaining today's moves in Indian and US markets using ONLY the numbers given + the news", "source_ids": [int]},
  "geopolitics": [ {"title": "", "summary": "2-3 sentences", "india_angle": "1-2 sentences", "source_ids": [int]} ],       // 2-3 items
  "business": [ {"title": "", "summary": "2 sentences", "management_lens": "which business concept this illustrates, 1 sentence", "source_ids": [int]} ], // 3-4 items, include at least one marketing/brand story if available
  "gd_topic": {"topic": "", "context": "2-3 sentences", "points_for": ["",""], "points_against": ["",""], "data_points": ["facts/figures from the headlines only"], "way_forward": "2 sentences"},
  "concept_deep": {"area": "", "name": "", "definition": "", "how_it_works": "4-6 sentences", "framework_steps": [""], "indian_example": "a real, well-known Indian company example", "interview_question": "", "answer_hint": "3-4 sentences"},
  "concepts_quick": [ {"area": "", "name": "", "one_liner": "", "example": ""} ],
  "case_practice": {"type": "guesstimate | profitability | market entry | pricing | growth | operations", "prompt": "", "hints": ["", "", ""]},
  "jargon_of_the_day": {"term": "", "meaning": "", "use_in_a_sentence": ""},
  "quiz": [ {"question": "", "options": ["", "", "", ""], "answer_index": 0, "explanation": ""} ]
}
"""


def build_prompt(date_str: str, headlines: list[dict], markets: list[dict], concept_plan: dict,
                 week_digest: list[str], is_sunday: bool) -> str:
    news_lines = "\n".join(
        f"[{h['id']}] ({h['source']}) {h['title']} :: {h['summary'][:220]}" for h in headlines
    )
    market_lines = "\n".join(
        f"- {m['name']}: {m['value']} ({m['change_pct']:+.2f}%, as of {m['as_of']})" for m in markets
    ) or "- (market data unavailable today: do not state any index levels)"

    quiz_rule = (
        "It is SUNDAY: make 'quiz' 8 multiple-choice questions testing the past week's briefs "
        "(digest below) plus this week's concepts."
        if is_sunday else
        "Make 'quiz' 3 quick multiple-choice questions on TODAY's brief."
    )

    return f"""You are the editor of a daily current-affairs and management brief for Ved, a PGDM (MBA) student
in India (Operations & Analytics majors, mechanical engineer) preparing for internship interviews,
group discussions (GD) and case interviews across marketing, sales, finance, operations and strategy.
It should take about 15-20 minutes to read. Date: {date_str} (IST).

STRICT RULES
- News sections: use ONLY the numbered headlines below. Cite them via source_ids. Never invent facts,
  numbers, quotes or events. If a section has no good material, return fewer items.
- Market numbers: use ONLY the figures listed under MARKET DATA.
- Prefer stories with lasting relevance (policy, macro, big deals, geopolitics) over celebrity/crime/sports.
- Write crisp, interview-ready English. Explain jargon briefly.
- Concept Corner: deep concept area = "{concept_plan['focus']}". Quick concepts areas = {concept_plan['quick_areas']}.
  Do NOT repeat any of these previously covered concepts: {concept_plan['avoid']}.
  Concepts may come from your general management knowledge; tie them to today's news when natural.
- {quiz_rule}
{SCHEMA_HINT}

MARKET DATA
{market_lines}

HEADLINES
{news_lines}

PAST WEEK DIGEST (for the quiz / continuity)
{chr(10).join(week_digest) or '(none yet)'}
"""


def generate_brief(prompt: str) -> dict:
    key = os.environ["GEMINI_API_KEY"]
    models = [os.environ["GEMINI_MODEL"]] if os.environ.get("GEMINI_MODEL") else []
    for m in DEFAULT_MODELS + _available_models(key):
        if m not in models:
            models.append(m)
    models = models[:6]
    print("  gemini models to try:", ", ".join(models))
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
    }
    last_err = None
    for model in models:
        for attempt in range(2):
            try:
                r = requests.post(API.format(model=model), json=body, timeout=180,
                                  headers={"x-goog-api-key": key})
                if r.status_code == 404:
                    raise LookupError(f"model {model} not found")
                if r.status_code in (429, 500, 503):
                    raise RuntimeError(f"{model}: HTTP {r.status_code}")
                r.raise_for_status()
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = json.loads(text)
                data["_model"] = model
                return data
            except LookupError as exc:
                last_err = exc
                print(f"  gemini: {exc}, trying next model")
                break  # try next model
            except Exception as exc:
                last_err = exc
                print(f"  gemini: {model} attempt {attempt + 1} failed: {exc}")
                time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"Gemini failed: {last_err}")
