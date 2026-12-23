"""Step 4 – save the brief to the repo and (optionally) send it to Telegram."""
from __future__ import annotations

import html
import json
import os
import re
from pathlib import Path

import requests

ROOT = Path(__file__).parent


def log(msg: str) -> None:
    print(f"[deliver] {msg}", flush=True)


def save(brief: str, items: list[dict], date: str) -> Path:
    briefs = ROOT / "briefs"
    briefs.mkdir(exist_ok=True)
    path = briefs / f"{date}.md"
    path.write_text(brief, encoding="utf-8")
    (briefs / "latest.md").write_text(brief, encoding="utf-8")

    data = ROOT / "data"
    data.mkdir(exist_ok=True)
    serializable = [dict(i, created=i["created"].isoformat() if i["created"] else None)
                    for i in items]
    (data / f"{date}.json").write_text(json.dumps(serializable, indent=1, ensure_ascii=False),
                                       encoding="utf-8")
    log(f"saved {path.relative_to(ROOT)}")
    return path


LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def to_telegram_html(md: str) -> str:
    """Turn the brief's simple Markdown into Telegram HTML: bold headings, • bullets, clickable links."""
    out = []
    for line in md.splitlines():
        s = line.strip()
        if s in ("---", "***"):
            continue
        s = html.escape(s, quote=False)
        s = LINK_RE.sub(lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}">{m.group(1)}</a>', s)
        s = BOLD_RE.sub(r"<b>\1</b>", s)
        s = re.sub(r"(?<![\w*])_(.+?)_(?![\w*])", r"<i>\1</i>", s)
        if s.startswith("# "):
            out += [f"<b><u>{s[2:]}</u></b>", ""]   # title, underlined, then a blank line
            continue
        elif s.startswith("## ") or s.startswith("### "):
            if out and out[-1] != "":
                out.append("")
            out += [f"<b><u>{s.lstrip('#').strip()}</u></b>", ""]   # section heading + blank line
            continue
        elif s.startswith(("- ", "* ")):
            s = "• " + s[2:]
            if out and out[-1].startswith("• "):
                out.append("")            # blank line between items, easier to read
        if s == "" and (not out or out[-1] == ""):
            continue                      # no double blank lines
        out.append(s)
    return "\n".join(out).strip()


def _chunks(text: str, limit: int = 3900) -> list[str]:
    chunks, buf = [], ""
    for line in text.splitlines(keepends=True):   # tags never span lines, so this is safe
        if buf and len(buf) + len(line) > limit:
            chunks.append(buf)
            buf = ""
        buf += line
    if buf.strip():
        chunks.append(buf)
    return chunks


def telegram(brief: str, cfg: dict, repo_url: str | None) -> None:
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not cfg.get("enabled") or not token or not chat:
        log("Telegram not configured – skipped")
        return
    body = to_telegram_html(brief)
    if repo_url:
        body += f'\n\n<a href="{html.escape(repo_url)}">Full brief on GitHub</a>'
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    chunks = _chunks(body)
    for c in chunks:
        r = requests.post(url, json={"chat_id": chat, "text": c, "parse_mode": "HTML",
                                     "disable_web_page_preview": True}, timeout=30)
        if r.status_code == 400:      # formatting rejected – send that part as plain text
            log(f"Telegram rejected HTML ({r.text[:120]}) – resending as plain text")
            plain = re.sub(r"<[^>]+>", "", c)
            r = requests.post(url, json={"chat_id": chat, "text": html.unescape(plain),
                                         "disable_web_page_preview": True}, timeout=30)
        if not r.ok:
            log(f"Telegram error {r.status_code}: {r.text[:200]}")
            return
    log(f"sent to Telegram ({len(chunks)} message(s))")
