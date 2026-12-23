# Research Agent – a daily news brief for any niche

At the times you choose, GitHub Actions collects the last 24 hours of news for your niche from free
sources (news sites, blogs, Google News, YouTube channels, Hacker News, and more), a free
AI model on Groq writes a short brief, and the brief arrives in Telegram. Every brief is
also saved in [`briefs/`](briefs/).

```
collect.py  →  rank.py  →  brief.py  →  deliver.py      (run.py runs all four)
 free sources  24h filter   Groq writes   saves to briefs/
               dedupe/top N the brief     + sends to Telegram
```

Cost: **$0** – GitHub Actions free minutes, Groq free tier, Telegram, cron-job.org.

## Setup (one time, ~10 minutes)

1. **Groq key** – <https://console.groq.com> → API Keys → Create key.
2. **Telegram bot** – in Telegram, message **@BotFather** → `/newbot` → copy the token.
   Open your new bot, press Start and send it any message. Then open
   `https://api.telegram.org/bot<TOKEN>/getUpdates` in your browser and copy the number after `"chat":{"id":`.
3. **Secrets** – in this repo: Settings → Secrets and variables → Actions → New repository secret:

   | Name | Value |
   |---|---|
   | `GROQ_API_KEY` | your Groq key |
   | `TELEGRAM_TOKEN` | your bot token |
   | `TELEGRAM_CHAT_ID` | your chat id |

4. **Test** – Actions tab → *Daily Brief* → **Run workflow**. The brief arrives in Telegram in a few minutes.
5. **Schedule** – set up cron-job.org (below) so it runs by itself every day.

Never paste your keys anywhere except GitHub secrets. Turn on two-factor login on GitHub and Groq.

## Change the niche – edit 2 files

**1. [`config.yaml`](config.yaml) – where to look**
- `brief:` → your brief's `title` and `topic`.
- `rss: feeds:` → news sites, blogs and searches for your niche. Any site with an RSS feed works.
  - **Google News works for any topic**:
    `https://news.google.com/rss/search?q=YOUR+WORDS+when:1d&hl=en-US&gl=US&ceid=US:en`
    (use `+` for spaces, `OR` between options, `%22` around exact phrases).
  - **YouTube channels**: `https://www.youtube.com/feeds/videos.xml?channel_id=CHANNEL_ID`
- Turn off sources that don't fit your niche with `enabled: false`
  (Hacker News, Hugging Face and GitHub are for tech / AI niches).

**2. [`prompts/brief.md`](prompts/brief.md) – what to write**
- First line: who the brief is for.
- The sections of the brief (keep `# {TITLE} – {DATE}` as the first heading).
- Extra rules for your niche (for example, for health: "never give medical advice").

Test a new feed by opening it in your browser first: if you see a page of text/code, it works.

## Schedule it with cron-job.org (exact times)

GitHub's own schedule often starts late or not at all, so a free timer at cron-job.org
starts the workflow at the exact minute instead.

1. **GitHub token** – profile picture → Settings → Developer settings → Personal access tokens →
   **Fine-grained tokens** → Generate new token. Repository access: *Only select repositories* →
   this repo. Permissions: **Actions → Read and write**. Copy the token.
2. **cron-job.org** – sign up free, set your time zone in Settings, then **Create cronjob**:
   - URL: `https://api.github.com/repos/YOUR_USERNAME/YOUR_REPO/actions/workflows/daily.yml/dispatches`
   - Schedule: every day at your time (make one job per time, e.g. 10:00 and 19:00)
   - Advanced → Request method: **POST**
   - Advanced → Headers:
     - `Authorization` = `Bearer YOUR_TOKEN`
     - `Accept` = `application/vnd.github+json`
     - `Content-Type` = `application/json`
   - Advanced → Request body: `{"ref":"main"}`
3. Click **Test run** – status **204** means it worked and a run appears in the Actions tab.

If the test shows 401 the token is wrong (or `Bearer ` is missing), 404 means a wrong repo or
file name, and 422 means the request body is missing or wrong. When the token expires,
create a new one and paste it into each job.

## Run on your computer

```bash
pip install -r requirements.txt
python run.py
```
Set `GROQ_API_KEY` (and the Telegram values) as environment variables first, or it saves a plain link list instead.
