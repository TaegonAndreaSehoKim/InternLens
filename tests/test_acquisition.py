import gzip
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from scripts import refresh_job_corpus as cli
from src.ingestion import acquisition, board_fetch, board_plan
from src.ingestion.acquisition import Policy, acquire
from src.ingestion.board_plan import Board, plan_boards
from src.preprocessing.job_parser import load_all_job_postings
from src.ranking.baseline_scorer import _has_any_internship_signal


NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)
SMALL = Policy(discovery_budget=0, min_active_jobs=1, min_companies=1)
GH = {
    "title": "Software Intern", "id": 11, "company_name": "Official Co-op Opportunities",
    "content": "<p>Write software in Python.</p>", "absolute_url": "https://example.org/jobs/11",
    "first_published": "2026-11-01T00:00:00Z", "updated_at": "2026-12-11T00:00:00Z",
    "location": {"name": "Atlanta, GA"},
}
LEVER = {
    "id": "post1", "text": "Design Intern", "categories": {"commitment": "Intern", "location": "Seattle"},
    "descriptionPlain": "Design and test prototypes.", "hostedUrl": "https://jobs.lever.co/demo/post1",
    "applyUrl": "javascript:broken",
}
ASHBY = {
    "id": "post2", "jobUrl": "https://jobs.ashbyhq.com/y/post2", "title": "Robotics Intern",
    "isListed": True, "location": "New York", "descriptionPlain": "Design robotics components.",
}
LEAD = {"provider": "greenhouse", "board": "official", "company_name": "Incorrect Name", "count": 1}


def registry(root: Path, *, greenhouse=(), lever=(), ashby=()):
    directory = root / "data/source_registry"
    directory.mkdir(parents=True, exist_ok=True)
    for provider, entries in (("greenhouse", greenhouse), ("lever", lever), ("ashby", ashby)):
        (directory / f"{provider}_targets.json").write_text(json.dumps(entries), encoding="utf-8")
    return directory


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(board_plan, "discover_boards", lambda **_: [LEAD])
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *a, **kw: [GH])
    monkeypatch.setattr(board_fetch, "fetch_lever_postings", lambda *a, **kw: [LEVER])
    monkeypatch.setattr(board_fetch, "fetch_ashby_jobs", lambda *a, **kw: [ASHBY])


def read_jobs(root: Path, now=NOW):
    return load_all_job_postings(root / "data/acquired/jobs", now=now)


def unavailable(*args, **kwargs):
    raise OSError("offline")


def test_default_cli_discovers_verifies_and_reports(tmp_path, monkeypatch):
    registry(tmp_path, ashby=[{"board": "y"}], lever=[{"site_name": "demo", "internship_only": False}])
    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["refresh", "--min-active-jobs", "3", "--report-file", "audit.json"])
    cli.main()
    report = json.loads((tmp_path / "audit.json").read_text())
    assert report["ok"] and report["published"]
    assert report["verified_jobs"] == report["verified_companies"] == 3
    assert report["verified_by_origin"] == {"registry": 2, "directory": 1}
    assert report["by_provider"] == {"greenhouse": 1, "lever": 1, "ashby": 1}
    root = tmp_path / "data/acquired"
    assert json.loads((root / "report.json").read_text()) == report
    assert not (tmp_path / "data/processed").exists()
    jobs = {p["source"]: p for p in load_all_job_postings(root / "jobs")}
    assert jobs["greenhouse"]["company"] == "Official"
    assert jobs["greenhouse"]["posting_date"] == "2026-11-01"
    assert jobs["lever"]["application_url"] == "" and jobs["lever"]["source_url"] == LEVER["hostedUrl"]
    with gzip.open(root / "raw/greenhouse/official.json.gz", "rt") as stream:
        assert json.load(stream) == [GH]


def test_no_publication_when_empty_or_too_few_companies(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}])
    acquire(tmp_path, SMALL, now=NOW)
    marker = tmp_path / "data/acquired/report.json"
    published = marker.read_bytes()
    report = acquire(tmp_path, Policy(discovery_budget=0, min_active_jobs=1), now=NOW)
    assert report["violations"] == ["Too few newly verified employers."]
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *a, **kw: [])
    report = acquire(tmp_path, SMALL, now=NOW)
    assert report["successful_source_count"] == 1 and report["productive_source_count"] == 0
    assert not report["ok"] and not report["published"] and report["verified_jobs"] == 0
    assert marker.read_bytes() == published and len(read_jobs(tmp_path)) == 1


def test_dry_run_and_missing_directory_do_not_write_snapshot(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}])
    monkeypatch.setattr(board_plan, "discover_boards", unavailable)
    report = acquire(tmp_path, Policy(min_active_jobs=1, min_companies=1), dry_run=True, now=NOW)
    assert report["discovery"]["status"] == "fallback"
    assert report["ok"] and not report["published"]
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == ["source_registry"]


def test_verified_data_coverage_counts_only_distinct_fresh_ats_jobs(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}], lever=[{"site_name": "demo"}])
    role = {**GH, "title": "Data Engineer Intern"}
    other = {**GH, "id": 12, "title": "Data Analyst Intern", "absolute_url": "https://example.org/jobs/12"}
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *a, **kw: [role, role, other])
    result = acquire(tmp_path, SMALL, now=NOW)
    assert result["verified_jobs"] == 3
    assert result["verified_data_internships"] == 2 and result["verified_data_companies"] == 1
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", unavailable)
    retry = acquire(tmp_path, SMALL, now=NOW + timedelta(days=1))
    assert retry["retained_jobs"] == 2
    assert retry["verified_data_internships"] == retry["verified_data_companies"] == 0


def test_failed_boards_retain_only_until_original_deadline(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}], lever=[{"site_name": "demo"}])
    acquire(tmp_path, SMALL, now=NOW)
    initial = {j["source"]: j for j in read_jobs(tmp_path)}
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", unavailable)
    later = NOW + timedelta(days=1)
    report = acquire(tmp_path, SMALL, now=later)
    assert report["failed_source_count"] == report["retained_jobs"] == 1
    assert report["verified_companies"] == report["verified_jobs"] == 1
    current = {j["source"]: j for j in read_jobs(tmp_path, later)}
    assert current["greenhouse"] == initial["greenhouse"]
    assert current["lever"]["first_seen_at"] == initial["lever"]["first_seen_at"]
    assert current["lever"]["fetched_at"] == later.isoformat()
    strict = Policy(discovery_budget=0, min_active_jobs=1, min_companies=1, max_failed_sources=0)
    assert not acquire(tmp_path, strict, now=later)["ok"]
    result = acquire(tmp_path, SMALL, now=NOW + timedelta(days=7))
    assert result["removed_jobs"] == 1 and not result["retained_jobs"]


@pytest.mark.parametrize("disabled", [True, False])
def test_disabled_or_confirmed_empty_board_removes_old_jobs_immediately(tmp_path, monkeypatch, disabled):
    registry(tmp_path, greenhouse=[{"board_token": "a"}], lever=[{"site_name": "demo"}])
    acquire(tmp_path, SMALL, now=NOW)
    registry(tmp_path, greenhouse=[{"board_token": "a", "active": not disabled}], lever=[{"site_name": "demo"}])
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *args, **kwargs: [])
    result = acquire(tmp_path, SMALL, now=NOW)
    assert result["removed_jobs"] == 1
    assert result["entries_selected"] == (1 if disabled else 2)
    assert [j["source"] for j in read_jobs(tmp_path)] == ["lever"]


def test_rotated_boards_are_revisited_when_directory_unavailable(tmp_path, monkeypatch):
    registry(tmp_path, lever=[{"site_name": "demo"}])
    policy = Policy(min_active_jobs=1, min_companies=1)
    acquire(tmp_path, policy, now=NOW)
    monkeypatch.setattr(board_plan, "discover_boards", lambda **kw: [{**LEAD, "provider": "ashby", "board": "y"}])
    report = acquire(tmp_path, policy, now=NOW + timedelta(days=1))
    assert report["retained_jobs"] == 1 and report["new_jobs"] == 1
    monkeypatch.setattr(board_plan, "discover_boards", unavailable)
    report = acquire(tmp_path, policy, now=NOW + timedelta(days=2))
    assert report["discovery"]["status"] == "fallback"
    assert report["verified_jobs"] == 3 and report["retained_jobs"] == 0


def test_candidates_rotate_while_curated_and_inactive_take_precedence(tmp_path, monkeypatch):
    directory = registry(tmp_path, greenhouse=[
        {"board_token": "Hidden", "active": False}, {"board_token": "Kept", "company_name": "Owner"},
    ])
    names = ["hidden", "KEPT", "first", "second", "third", "fourth", "fifth"]
    monkeypatch.setattr(board_plan, "discover_boards", lambda **kw: [{**LEAD, "board": n} for n in names])
    def plan(day):
        rows, _, info = plan_boards(directory, previous=[], now=day, budget=3, timeout=1)
        assert info["eligible"] == 5 and info["selected"] == 3 and info["rotated"] == 1
        assert rows[0].company_name == "Owner"
        return [r.board for r in rows]
    today = plan(NOW)
    assert today[:3] == ["Kept", "first", "second"]
    assert today == plan(NOW) and today[-1] != plan(NOW + timedelta(days=1))[-1]


def test_data_rotation_shares_budget_and_preserves_general_coverage(tmp_path, monkeypatch):
    directory = registry(tmp_path, greenhouse=[
        {"board_token": "owner", "company_name": "Registry"}, {"board_token": "hidden", "active": False},
    ])
    fixed = [f"major{i}" for i in range(6)]
    tail = ["alias", "alternate", "one", "two", "three", "double", "other", "smaller", "last"]
    companies = {"alias": "REGISTRY", "alternate": "Major0", "double": "TWO"}
    hints = {"hidden", "owner", *tail[:6]}
    leads = [{**LEAD, "board": b, "company_name": companies.get(b, b), "data_internship": b in hints}
             for b in ["hidden", "owner", *fixed, *tail]]
    monkeypatch.setattr(board_plan, "discover_boards", lambda **kw: leads)

    def plan(day):
        boards, _, info = plan_boards(directory, previous=[], now=day, budget=9, timeout=1)
        names = [b.board for b in boards]
        assert names[:7] == ["owner", *fixed]
        assert len(names) == len(set(names)) == 10 and "hidden" not in names
        assert info["selected"] == 9 and info["rotated"] == 3
        assert info["data_rotation_candidates"] == 3 and info["data_rotated"] == 1
        return names[-3:]

    days = [plan(NOW + timedelta(days=i)) for i in range(len(tail))]
    assert plan(NOW.astimezone(timezone(timedelta(hours=14)))) == days[0]
    assert {rows[0] for rows in days[:3]} == {"one", "two", "three"}
    assert {name for rows in days for name in rows} == set(tail)
    assert {name for rows in days for name in rows[1:]} & {"one", "two", "three"}


def test_unused_data_slots_return_to_general_rotation(tmp_path, monkeypatch):
    directory = registry(tmp_path)
    leads = [{**LEAD, "board": f"b{i}", "company_name": f"C{i}", "data_internship": i == 40}
             for i in range(45)]
    monkeypatch.setattr(board_plan, "discover_boards", lambda **kw: leads)
    boards, _, info = plan_boards(directory, previous=[], now=NOW, budget=36, timeout=1)
    assert info["rotated"] == 12 and info["data_rotated"] == 1
    assert boards[24].board == "b40"
    assert len({b.key for b in boards}) == 36


def test_small_budget_keeps_original_general_rotation(tmp_path, monkeypatch):
    directory = registry(tmp_path)
    leads = [{**LEAD, "board": f"b{i}", "company_name": f"C{i}", "data_internship": True}
             for i in range(8)]
    monkeypatch.setattr(board_plan, "discover_boards", lambda **kw: leads)
    boards, _, info = plan_boards(directory, previous=[], now=NOW, budget=6, timeout=1)
    assert info["rotated"] == 2 and info["data_rotated"] == 0
    assert len(boards) == 6
    for row in leads:
        row.pop("data_internship")
    assert plan_boards(directory, previous=[], now=NOW, budget=6, timeout=1)[0] == boards


@pytest.mark.parametrize("board", ["../secret", "CON", "nul", "a/b", "a%20b", "bad?"])
def test_unsafe_targets_never_become_paths(board):
    with pytest.raises(ValueError):
        Board("lever", board, "Employer", "registry")


def test_filter_dedup_deadlines_and_ranking_parity(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}], lever=[{"site_name": "demo", "internship_only": False}])
    rows = [
        {**GH, "application_deadline": "2026-12-17"},
        {**GH, "id": 12, "absolute_url": GH["absolute_url"] + "?utm_campaign=dup", "content": "Other text"},
        {**GH, "id": 13, "application_deadline": "2026-11-14T13:00:00Z"},
        {**GH, "id": 14, "title": "Don't see internships you are looking for?"},
        {**GH, "id": 15, "title": "연구 인턴", "absolute_url": "https://example.org/jobs/15"},
        {**GH, "id": 16, "title": "Developer", "absolute_url": "https://example.org/jobs/16",
         "content": "As an SDET intern, you'll write test tools."},
    ]
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *a, **kw: rows)
    monkeypatch.setattr(board_fetch, "fetch_lever_postings", lambda *a, **kw: [
        {"id": "17", "text": "Executive", "descriptionPlain": "We offer benefits to interns."}
    ])
    result = acquire(tmp_path, SMALL, now=NOW)
    assert result["verified_jobs"] == 3 and result["duplicates"] == 1
    assert result["rejected"] == {"expired": 1, "general_interest": 1, "not_internship": 1}
    jobs = read_jobs(tmp_path)
    assert all(_has_any_internship_signal(j) for j in jobs)
    assert len(read_jobs(tmp_path, NOW + timedelta(days=2))) == 2


def test_failure_during_publication_rolls_back(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}])
    acquire(tmp_path, SMALL, now=NOW)
    before = read_jobs(tmp_path)
    replace = acquisition.os.replace
    def fail_install(src, dest):
        if Path(src).name == "new":
            raise PermissionError("blocked")
        replace(src, dest)
    monkeypatch.setattr(acquisition.os, "replace", fail_install)
    with pytest.raises(PermissionError, match="blocked"):
        acquire(tmp_path, SMALL, now=NOW + timedelta(days=1))
    assert read_jobs(tmp_path) == before
    assert not list((tmp_path / "data").glob(".acquisition*"))


def test_refuse_foreign_directory_or_concurrent_refresh(tmp_path):
    root = tmp_path / "data/acquired"
    root.mkdir(parents=True)
    note = root / "note.txt"
    note.write_text("keep")
    with pytest.raises(ValueError, match="unrecognized"):
        acquire(tmp_path, SMALL)
    lock = tmp_path / "data/.acquisition.lock"
    lock.write_text("123")
    with pytest.raises(RuntimeError, match="Another refresh"):
        acquire(tmp_path, SMALL)
    assert note.read_text() == "keep" and lock.read_text() == "123"

def test_malformed_board_does_not_erase_previous_jobs(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "a"}], lever=[{"site_name": "demo"}])
    acquire(tmp_path, SMALL, now=NOW)
    monkeypatch.setattr(board_fetch, "fetch_greenhouse_jobs", lambda *a, **kw: [{"unexpected": 1}])
    report = acquire(tmp_path, SMALL, now=NOW + timedelta(days=1))
    assert report["failed_source_count"] == report["retained_jobs"] == 1
    assert len(read_jobs(tmp_path)) == 2


@pytest.mark.parametrize("switches", [[], ["--registry-only"]])
def test_report_cannot_overwrite_published_data(monkeypatch, tmp_path, switches):
    monkeypatch.setattr(cli, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["refresh", *switches, "--report-file", "data/acquired/report.json"])
    with pytest.raises(ValueError, match="outside data/acquired"):
        cli.main()

def test_duplicate_only_board_does_not_count_towards_minimum(tmp_path):
    registry(tmp_path, greenhouse=[{"board_token": "one"}, {"board_token": "two"}])
    policy = Policy(discovery_budget=0, min_successful_sources=2, min_active_jobs=1, min_companies=1)
    report = acquire(tmp_path, policy, now=NOW)
    assert report["successful_source_count"] == 2 and report["productive_source_count"] == 1
    assert report["verified_by_origin"] == {"registry": 1}
    assert not report["ok"]


def test_failed_rollback_keeps_backup(tmp_path, monkeypatch):
    registry(tmp_path, greenhouse=[{"board_token": "one"}])
    acquire(tmp_path, SMALL, now=NOW)
    before = read_jobs(tmp_path)
    replace = acquisition.os.replace

    def fail_twice(src, dest):
        if Path(dest).name == "acquired":
            Path(dest).mkdir(exist_ok=True)
            raise PermissionError("blocked")
        replace(src, dest)

    monkeypatch.setattr(acquisition.os, "replace", fail_twice)
    with pytest.raises(RuntimeError, match="Restore the previous snapshot"):
        acquire(tmp_path, SMALL, now=NOW + timedelta(days=1))
    [backup] = (tmp_path / "data").glob(".acquisition-*/previous/jobs")
    assert load_all_job_postings(backup, now=NOW) == before
