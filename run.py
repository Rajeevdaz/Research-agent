"""Run the whole pipeline: collect → rank → brief → deliver.

    python run.py
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

from brief import build_brief
from collect import collect_all
from deliver import save, telegram
from rank import rank


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles
    config = yaml.safe_load(Path(__file__).with_name("config.yaml").read_text(encoding="utf-8"))

    date = datetime.now(ZoneInfo(config.get("timezone", "Asia/Kolkata"))).date().isoformat()
    print(f"=== Research Agent · {config.get('brief', {}).get('title', 'Daily Brief')} · {date} ===", flush=True)

    raw, notes = collect_all(config)
    ranked = rank(raw, config)
    print(f"[rank] {len(raw)} collected → {len(ranked)} kept", flush=True)
    if not ranked:
        print("Nothing collected – every source failed. Aborting.", flush=True)
        return 1

    brief, used_ai = build_brief(ranked, date, dict(config["groq"], brief=config.get("brief", {})), notes)
    path = save(brief, ranked, date)

    repo = os.getenv("GITHUB_REPOSITORY")
    repo_url = f"https://github.com/{repo}/blob/main/briefs/{path.name}" if repo else None
    telegram(brief, config.get("telegram", {}), repo_url)

    print(f"=== done · {'brief written' if used_ai else 'raw digest'} → {path} ===", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
