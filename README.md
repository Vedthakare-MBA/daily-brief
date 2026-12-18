# The Daily Brief

An email that arrives every night at **9:30 PM IST** with a 15–20 minute brief for interview, GD and case prep:

| Section | What's in it |
|---|---|
| Markets | Nifty, Sensex, Bank Nifty, S&P 500, Nasdaq, Dow, Brent, gold, USD/INR, US 10Y (real numbers from Yahoo Finance), plus why they moved |
| India & the Economy | 3 stories, each with "why it matters" |
| Geopolitics | 2–3 stories, each with the India angle |
| Business & Brands | 3–4 deals, launches and campaigns, each tagged with the management concept it shows |
| Concept Corner | 1 deep concept (rotating focus area) + 2 quick concepts from other areas, never repeated |
| GD Topic | Context, points for and against, data to quote, way forward |
| Case Practice | A guesstimate or case prompt with hints |
| Jargon of the Day | One business term, used in a sentence |
| Quiz | 3 questions daily; a full 8-question revision quiz on Sundays |

Every brief is also saved to a searchable archive on GitHub Pages (`docs/`).

**Concept focus by day:** Mon Marketing · Tue Finance · Wed Operations · Thu Strategy · Fri Sales · Sat Economics & Analytics · Sun HR & Leadership. Change it in `config/concepts.json`.

## How it works

```
GitHub Actions (cron, free)
  → src/news.py      reads ~17 RSS feeds (config/feeds.json), drops stale and duplicate stories
  → src/markets.py   pulls real closing prices
  → src/llm.py       Gemini (free tier) writes the brief as JSON, citing only the given headlines
  → src/main.py      renders templates/brief.html → emails it → archives to data/ and docs/
```

If the AI step fails, you still get an email with the raw headlines.

## One-time setup

1. **Secrets:** in the repo, go to *Settings → Secrets and variables → Actions → New repository secret*.
   - `GEMINI_API_KEY` (required): a free key from Google AI Studio (aistudio.google.com → Get API key)
   - **Telegram (recommended):** in Telegram, message @BotFather → `/newbot` → copy the token into the secret `TELEGRAM_BOT_TOKEN`. Open your new bot and press **Start**. The first run finds your chat id and prints it in `data/last_run.log`; add it as the secret `TELEGRAM_CHAT_ID`.
   - **Email (optional):** the bot uses the first option that is set up:
     1. *Gmail:* `GMAIL_ADDRESS` + `GMAIL_APP_PASSWORD` (needs 2-Step Verification on the Google account). `RECIPIENTS` is optional.
     2. *Resend:* `RESEND_API_KEY` from resend.com (free tier) + `RECIPIENTS` = the email you signed up to Resend with.
     3. *No Telegram and no email:* the brief is posted as an issue in this repo, and GitHub emails it to you as a notification. You receive these because you're watching your own repo; check *github.com/settings/notifications* if they don't arrive.
2. **Test:** *Actions → Daily Brief → Run workflow* (or edit `.github/run-now`). The brief should arrive within about 3 minutes. Every run writes its output to `data/last_run.log`.
3. **Archive site (optional):** *Settings → Pages → Deploy from a branch → `main` / `/docs`*. Pages on a private repo needs GitHub Pro, which is free with the GitHub Student Developer Pack.

## Customising

- Add or remove news sources: `config/feeds.json`
- Change the time: the `cron` line in `.github/workflows/daily-brief.yml` (it's in UTC; IST = UTC + 5:30)
- Pin a Gemini model: add a repository *variable* `GEMINI_MODEL`
- Preview the design without any keys: `python src/main.py --mock` → `out/latest_email.html`
