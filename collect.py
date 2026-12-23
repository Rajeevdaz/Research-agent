"""Step 1 – collect raw items from every source.

Every collector returns a list of dicts with the same shape:
    {source, title, text, url, score, comments, author, created}
`created` is a timezone-aware datetime (or None if the source has no date).
A failing source never stops the run: it is logged and skipped.
"""
from __future__ import annotations

import os
import re
import html
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser
import requests

UA = {"User-Agent": "Mozilla/5.0 (compatible; research-agent/1.0)"}


# ── helpers ────────────────────────────────────────────────────
def log(msg: str) -> None:
    print(f"[collect] {msg}", flush=True)


def parse_date(value) -> datetime | None:
    if not value:
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    s = str(value).strip()
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = parsedate_to_datetime(s)  # RFC 2822 / Twitter style
        except (TypeError, ValueError):
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def clean(text: str | None, limit: int = 400) -> str:
    if not text:
        return ""
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def item(source, title, url, text="", score=0, comments=0, author="", created=None):
    return {
        "source": source,
        "title": clean(title, 200),
        "text": clean(text),
        "url": url,
        "score": int(score or 0),
        "comments": int(comments or 0),
        "author": author or "",
        "created": created,
    }


# ── free sources ───────────────────────────────────────────────
def hackernews(cfg, since: datetime) -> list[dict]:
    out, seen = [], set()
    ts = int(since.timestamp())
    for q in cfg["queries"]:
        r = requests.get(
            "https://hn.algolia.com/api/v1/search",
            params={
                "query": q,
                "tags": "story",
                "numericFilters": f"created_at_i>{ts},points>{cfg['min_points']}",
                "hitsPerPage": 30,
            },
            timeout=20,
        )
        r.raise_for_status()
        for h in r.json()["hits"]:
            if h["objectID"] in seen:
                continue
            seen.add(h["objectID"])
            hn_link = f"https://news.ycombinator.com/item?id={h['objectID']}"
            out.append(item(
                "hackernews", h.get("title"), h.get("url") or hn_link,
                text=f"HN discussion: {hn_link}",
                score=h.get("points"), comments=h.get("num_comments"),
                author=h.get("author"), created=parse_date(h.get("created_at")),
            ))
    return out


def rss(cfg, since: datetime) -> list[dict]:
    out = []
    for name, url in cfg["feeds"].items():
        try:
            r = requests.get(url, headers=UA, timeout=20)
            r.raise_for_status()
            feed = feedparser.parse(r.content)
        except Exception as e:  # one bad feed must not kill the rest
            log(f"  feed {name} failed: {e}")
            continue
        for e in feed.entries[:30]:
            created = parse_date(e.get("published") or e.get("updated"))
            out.append(item(
                "rss", e.get("title"), e.get("link"),
                text=e.get("summary", ""), author=name, created=created,
            ))
    return out


def hf_models(cfg, since: datetime) -> list[dict]:
    r = requests.get(
        "https://huggingface.co/api/models",
        params={"sort": "trendingScore", "limit": cfg["trending_models"]},
        timeout=20,
    )
    r.raise_for_status()
    return [
        item(
            "hf_models", m["id"], f"https://huggingface.co/{m['id']}",
            text=f"Trending model · task: {m.get('pipeline_tag', '?')} · "
                 f"{m.get('downloads', 0):,} downloads",
            score=m.get("likes"), created=None,  # trending list, not time-bound
        )
        for m in r.json()
    ]


def hf_papers(cfg, since: datetime) -> list[dict]:
    r = requests.get(
        "https://huggingface.co/api/daily_papers",
        params={"limit": cfg["daily_papers"]},
        timeout=20,
    )
    r.raise_for_status()
    out = []
    for p in r.json():
        paper = p.get("paper", {})
        out.append(item(
            "hf_papers", paper.get("title") or p.get("title"),
            f"https://huggingface.co/papers/{paper.get('id')}",
            text=paper.get("summary", ""), score=paper.get("upvotes"),
            created=None,  # "daily papers" is already a daily list
        ))
    return out


def github(cfg, since: datetime) -> list[dict]:
    headers = dict(UA, Accept="application/vnd.github+json")
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    date = (datetime.now(timezone.utc) - timedelta(days=cfg["created_within_days"])).date()
    out, seen = [], set()
    for topic in cfg["topics"]:
        r = requests.get(
            "https://api.github.com/search/repositories",
            params={"q": f"topic:{topic} created:>{date}", "sort": "stars",
                    "order": "desc", "per_page": cfg["per_topic"]},
            headers=headers, timeout=20,
        )
        r.raise_for_status()
        for repo in r.json().get("items", []):
            if repo["full_name"] in seen:
                continue
            seen.add(repo["full_name"])
            out.append(item(
                "github", repo["full_name"], repo["html_url"],
                text=repo.get("description") or "", score=repo["stargazers_count"],
                created=None,  # new-this-week repos ranked by stars
            ))
    return out


# ── orchestrator ───────────────────────────────────────────────
def collect_all(config: dict) -> tuple[list[dict], list[str]]:
    since = datetime.now(timezone.utc) - timedelta(hours=config["window_hours"])
    items, notes = [], []

    def run(name, fn, *args):
        t0 = time.time()
        try:
            got = fn(*args)
            items.extend(got)
            log(f"{name}: {len(got)} items ({time.time() - t0:.1f}s)")
        except Exception as e:
            log(f"{name}: FAILED – {e}")
            notes.append(f"{name} unavailable today ({' '.join(str(e).split())[:140]})")

    sources = [("hackernews", hackernews), ("rss", rss), ("huggingface", None),
               ("github", github)]
    for name, fn in sources:
        if not config.get(name, {}).get("enabled"):
            continue
        if name == "huggingface":
            if config[name].get("trending_models"):   # 0 = skip trending models
                run("hf_models", hf_models, config[name], since)
            run("hf_papers", hf_papers, config[name], since)
        else:
            run(name, fn, config[name], since)

    return items, notes
