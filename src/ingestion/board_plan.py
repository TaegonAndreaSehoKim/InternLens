"""Plan a bounded refresh. Directory entries are hints, never posting data."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx

from src.discovery.internship_feed import FEED_URL, discover_boards

PROVIDERS = {"greenhouse": "board_token", "lever": "site_name", "ashby": "board"}


@dataclass(frozen=True)
class Board:
    provider: str
    board: str
    company_name: str
    origin: str

    def __post_init__(self):
        if (self.provider not in PROVIDERS
                or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", self.board)
                or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", self.board, re.I)):
            raise ValueError(f"Invalid board: {self.provider}/{self.board}")

    @property
    def key(self) -> tuple[str, str]:
        return self.provider, self.board.lower()


def plan_boards(registry: Path, *, previous: list[dict], now: datetime,
                budget: int, timeout: float) -> tuple[list[Board], set[tuple[str, str]], dict]:
    curated = {}
    disabled = set()
    for provider, field in PROVIDERS.items():
        records = json.loads((registry / f"{provider}_targets.json").read_text(encoding="utf-8"))
        for row in records:
            slug = row[field].strip()
            board = Board(provider, slug, row.get("company_name") or slug, "registry")
            if row.get("active", True):
                curated[board.key] = board
            else:
                disabled.add(board.key)
    selected = [b for b in curated.values() if b.key not in disabled]
    discovery = {"url": FEED_URL, "budget": budget, "status": "disabled", "candidates": 0}
    if not budget:
        return selected, disabled, discovery

    leads = {}
    try:
        rows = discover_boards(timeout=timeout)
        if not rows:
            raise ValueError("No usable active board candidates in the directory.")
        discovery.update(status="ok", candidates=len(rows))
        for row in rows:
            candidate = Board(row["provider"], row["board"], row["company_name"], "directory")
            leads[candidate.key] = candidate
    except (httpx.HTTPError, ValueError, OSError) as error:
        # No unverified links are needed to revisit previously productive boards.
        discovery.update(status="fallback", error=str(error)[:300])
        leads.clear()
        for job in sorted(previous, key=lambda j: j["fetched_at"]):
            known = Board(job["source"], job["source_site"], job["company"], "previous")
            leads[known.key] = known

    pool = [b for key, b in leads.items() if key not in disabled and key not in curated]
    # Always check high-yield boards. Rotate the remaining slots once per UTC day.
    fixed = min(len(pool), budget - budget // 3)
    tail = pool[fixed:]
    slots = min(len(tail), budget - fixed)
    start = now.date().toordinal() * slots % len(tail) if slots else 0
    selected.extend(pool[:fixed])
    selected.extend((tail[start:] + tail[:start])[:slots])
    discovery.update(eligible=len(pool), selected=fixed + slots, rotated=slots)
    return selected, disabled, discovery
