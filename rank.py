"""Step 2 – keep the last 24h, remove duplicates, keep the best items per source."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit


def _norm_url(url: str | None) -> str:
    if not url:
        return ""
    p = urlsplit(url)
    host = p.netloc.lower().removeprefix("www.")
    if host == "x.com":
        host = "twitter.com"
    return f"{host}{p.path.rstrip('/')}".lower()


def _norm_title(title: str) -> str:
    title = re.sub(r"^(@\w+|r/\w+):\s*", "", title.lower())
    return re.sub(r"[^a-z0-9 ]", "", title)[:80]


def rank(items: list[dict], config: dict) -> list[dict]:
    since = datetime.now(timezone.utc) - timedelta(hours=config["window_hours"])

    # 1. time window (items without a date are curated "today" lists – keep them)
    fresh = [i for i in items if i["created"] is None or i["created"] >= since]

    # 2. de-duplicate by URL and by title; remember where else a story appeared
    by_key: dict[str, dict] = {}
    for it in sorted(fresh, key=lambda i: i["score"], reverse=True):
        keys = [k for k in (_norm_url(it["url"]), _norm_title(it["title"])) if k]
        existing = next((by_key[k] for k in keys if k in by_key), None)
        if existing:
            if it["source"] not in existing["also_on"] and it["source"] != existing["source"]:
                existing["also_on"].append(it["source"])
            continue
        it["also_on"] = []
        for k in keys:
            by_key[k] = it
    unique = list({id(v): v for v in by_key.values()}.values())

    # 3. best N per source (sorted by engagement); stories seen on several
    #    sources get a boost so they are never cut
    limits = config["limits_per_source"]
    out = []
    for source, n in limits.items():
        group = [i for i in unique if i["source"] == source]
        group.sort(key=lambda i: (len(i["also_on"]), i["score"]), reverse=True)
        out.extend(group[:n])
    return out
