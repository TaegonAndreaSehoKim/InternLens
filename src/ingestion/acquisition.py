"""Acquire a complete internship snapshot before replacing the last good one."""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from functools import partial
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from src.discovery.internship_feed import is_data_internship_title
from src.ingestion.admission import rejection_reason
from src.ingestion.board_fetch import fetch_board
from src.ingestion.board_plan import Board, PROVIDERS, plan_boards
from src.ingestion.snapshot_store import _cleanup_snapshot_workspace
from src.preprocessing.job_parser import load_job_posting, deduplicate_postings


@dataclass(frozen=True)
class Policy:
    discovery_budget: int = 36
    workers: int = 4
    timeout: float = 60
    min_successful_sources: int = 1
    max_failed_sources: int = 2
    min_active_jobs: int = 10
    min_companies: int = 3

    def __post_init__(self):
        if not 1 <= self.workers <= 8 or not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ValueError("Choose 1-8 workers and a positive request timeout.")
        if self.discovery_budget < 0 or min(self.min_successful_sources, self.max_failed_sources) < 0:
            raise ValueError("Discovery and source limits cannot be negative.")
        if min(self.min_active_jobs, self.min_companies) < 1:
            raise ValueError("Require at least one active job and one company.")


@contextmanager
def _workspace(data: Path):
    data.mkdir(parents=True, exist_ok=True)
    lock = data / ".acquisition.lock"
    try:
        handle = lock.open("x", encoding="ascii")
    except FileExistsError as exc:
        raise RuntimeError(f"Another refresh may be running. Check the PID in {lock}.") from exc
    try:
        with handle:
            handle.write(str(os.getpid()))
        workspace = Path(tempfile.mkdtemp(prefix=".acquisition-", dir=data)).resolve()
        workspace.relative_to(data)
        try:
            yield workspace
        except BaseException:
            # An interrupted rollback may leave both directories on disk.
            # Preserve the backup in that case, even if a new destination exists.
            if not (workspace / "previous").exists():
                _cleanup_snapshot_workspace(workspace)
            raise
        else:
            _cleanup_snapshot_workspace(workspace)
    finally:
        lock.unlink(missing_ok=True)


def _publish(staged: Path, destination: Path):
    backup = staged.parent / "previous"
    if destination.exists():
        os.replace(destination, backup)
    try:
        os.replace(staged, destination)
    except BaseException:
        if backup.exists():
            try:
                os.replace(backup, destination)
            except OSError as error:
                raise RuntimeError(f"Restore the previous snapshot from {backup}") from error
        raise


def _previous(destination: Path) -> list[dict]:
    if not destination.exists():
        return []
    marker = destination / "report.json"
    if (destination.resolve() != destination or not marker.is_file()
            or json.loads(marker.read_text(encoding="utf-8")).get("snapshot_version") != 1):
        raise ValueError(f"Refusing to overwrite unrecognized data in {destination}.")
    return [load_job_posting(p) for p in sorted((destination / "jobs").rglob("*.json"))]


def _link(job: dict) -> tuple:
    url = urlsplit(job.get("source_url") or job["application_url"])
    query = sorted((key, value) for key, value in parse_qsl(url.query, keep_blank_values=True)
                   if not key.lower().startswith("utm_") and key.lower() not in {"gh_src", "lever-source"})
    return url.netloc.lower(), url.path.rstrip("/"), urlencode(query)


def _merge(staged: Path, fresh: list[dict], previous: list[dict], exclude: set, now: datetime):
    # A successful fetch, including a confirmed empty board, replaces that
    # board completely. Failed or rotated boards keep their original expiry.
    prior = {j["job_id"]: j for j in previous}
    fresh_ids = {j["job_id"] for j in fresh}
    kept = [j for j in previous if j["job_id"] not in fresh_ids
            and (j["source"], j["source_site"].lower()) not in exclude
            and j.get("expires_at") and not rejection_reason(j, now=now)]
    ids, links, contents = set(), set(), set()
    candidates = []
    for job in fresh + kept:
        job_id = job["job_id"]
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", job_id):
            raise ValueError("Invalid posting identifier.")
        board = Board(job["source"], job["source_site"], job["company"], "snapshot")
        content = tuple(" ".join(job[k].casefold().split()) for k in ("company", "title", "location", "description"))
        link = _link(job)
        if job_id in ids or link in links or (content[-1] and content in contents):
            continue
        ids.add(job_id)
        contents.add(content)
        links.add(link)
        job["first_seen_at"] = prior.get(job_id, {}).get("first_seen_at") or job["fetched_at"]
        path = staged / "jobs" / board.provider / board.board / f"{job_id}.json"
        candidates.append((path, job))
    # Prefer a currently confirmed opening over a richer but cached duplicate.
    unique = deduplicate_postings(staged, candidates, prefer_first=True)
    current = []
    confirmed = []
    for path, job in unique:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(job, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")
        current.append(load_job_posting(path))
        if job["job_id"] in fresh_ids:
            confirmed.append(job)
    ids = {j["job_id"] for j in current}
    productive = Counter((j["source"], j["source_site"].lower()) for j in confirmed)
    data_jobs = [j for j in confirmed if is_data_internship_title(j["title"])]
    return {
        "total_processed_jobs": len(current),
        "verified_jobs": len(confirmed),
        "verified_companies": len({j["company"].casefold() for j in confirmed}),
        "verified_data_internships": len(data_jobs),
        "verified_data_companies": len({j["company"].casefold() for j in data_jobs}),
        "retained_jobs": len(current) - len(confirmed),
        "new_jobs": len(ids - prior.keys()),
        "removed_jobs": len(prior.keys() - ids),
        "duplicates": len(fresh) + len(kept) - len(current),
        "by_provider": dict(Counter(j["source"] for j in current)),
    }, productive


def _collect(staged: Path, boards: list[Board], policy: Policy, now: datetime):
    worker = partial(fetch_board, now=now, timeout=policy.timeout, raw_dir=staged / "raw")
    successes, failures, jobs = [], [], []
    reasons = Counter()
    with ThreadPoolExecutor(max_workers=policy.workers) as executor:
        # map preserves plan order, so request timing never decides a duplicate.
        for record, accepted in executor.map(worker, boards):
            if "error" in record:
                failures.append(record)
            else:
                successes.append(record)
                reasons.update(record["rejected"])
                jobs.extend(accepted)
    provider_summaries = {}
    for provider in PROVIDERS:
        records = [r for r in successes if r["provider"] == provider]
        provider_summaries[provider] = {
            "entries_fetched": len(records),
            "entries_failed": sum(r["provider"] == provider for r in failures),
            "scanned": sum(r["scanned"] for r in records),
            "admitted": sum(r["admitted"] for r in records),
        }
    return jobs, {
        "entries_selected": len(boards),
        "successful_source_count": len(successes),
        "failed_source_count": len(failures),
        "scanned": sum(r["scanned"] for r in successes),
        "total_filtered_jobs": len(jobs),
        "rejected": dict(reasons),
        "successful_sources": successes,
        "failed_sources": failures,
        "provider_summaries": provider_summaries,
    }


def acquire(project_root: Path, policy: Policy, *, dry_run: bool = False, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    data = (project_root / "data").resolve()
    destination = data / "acquired"
    with _workspace(data) as workspace:
        previous = _previous(destination)
        boards, disabled, discovery = plan_boards(
            data / "source_registry", previous=previous, now=now,
            budget=policy.discovery_budget, timeout=policy.timeout,
        )
        staged = workspace / "new"
        staged.mkdir()
        jobs, stats = _collect(staged, boards, policy, now)
        replaced = {(r["provider"], r["board"].lower()) for r in stats["successful_sources"]}
        counts, productive = _merge(staged, jobs, previous, replaced | disabled, now)
        by_origin = Counter()
        for record in stats["successful_sources"]:
            record["verified"] = productive[record["provider"], record["board"].lower()]
            by_origin[record["origin"]] += record["verified"]
        stats["verified_by_origin"] = dict(by_origin)
        stats["productive_source_count"] = len(productive)
        violations = []
        if stats["productive_source_count"] < policy.min_successful_sources:
            violations.append("Too few boards supplied eligible internships.")
        if stats["failed_source_count"] > policy.max_failed_sources:
            violations.append("Too many boards failed.")
        if counts["verified_jobs"] < policy.min_active_jobs:
            violations.append("Too few newly verified internships.")
        if counts["verified_companies"] < policy.min_companies:
            violations.append("Too few newly verified employers.")
        report = {
            "snapshot_version": 1, "started_at": now.isoformat(),
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "policy": asdict(policy), "discovery": discovery, **stats, **counts,
            "violations": violations, "ok": not violations, "dry_run": dry_run,
            "published": not violations and not dry_run,
        }
        if report["published"]:
            (staged / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
            _publish(staged, destination)
        return report
