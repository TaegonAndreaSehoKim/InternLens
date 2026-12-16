from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from src.storage.profile_store import (
    SCHEMA_VERSION,
    create_profile,
    create_recommendation_run,
    get_feedback_events,
    get_profile,
    get_profile_job_state,
    get_recommendation_run,
    initialize_database,
    list_recommendation_runs,
    upsert_profile_job_state,
)


def _profile_payload() -> dict:
    return {
        "profile_id": "user_001",
        "resume_text": "Python, machine learning, ranking systems",
        "degree_level": "master's",
        "grad_date": "2027-12",
        "preferred_roles": ["machine learning engineer intern"],
        "preferred_locations": ["remote", "california"],
        "target_industries": ["ai", "tech"],
        "sponsorship_need": True,
        "extracted_skills": ["python", "machine learning"],
        "years_of_experience": 1,
        "notes": "Interested in recommender systems",
    }


def test_initialize_database_migrates_recommendation_runs_for_suppress_similar_flag(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "internlens.db"

    with sqlite3.connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE recommendation_runs (
                run_id TEXT PRIMARY KEY,
                profile_id TEXT NOT NULL,
                jobs_dir TEXT NOT NULL,
                top_k INTEGER NOT NULL,
                eligible_only INTEGER NOT NULL,
                applyable_only INTEGER NOT NULL,
                include_feedback INTEGER NOT NULL,
                include_debug INTEGER NOT NULL,
                reranking_applied INTEGER NOT NULL,
                feedback_source TEXT,
                total_jobs_scored INTEGER NOT NULL,
                returned_jobs INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )

    initialize_database(db_path)

    with sqlite3.connect(db_path) as connection:
        columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(recommendation_runs)").fetchall()
        }

    assert "suppress_similar_results" in columns
    assert "overview_json" in columns


def test_upgrading_existing_profiles_keeps_runs_and_saved_jobs(tmp_path: Path) -> None:
    db_path = tmp_path / "internlens.db"
    create_profile(db_path, _profile_payload(), user_id="account")
    run = create_recommendation_run(
        db_path,
        user_id="account",
        profile_id="user_001",
        jobs_dir="data/sample_jobs",
        top_k=1,
        eligible_only=False,
        applyable_only=False,
        suppress_similar_results=False,
        include_feedback=False,
        include_debug=False,
        reranking_applied=False,
        feedback_source=None,
        total_jobs_scored=4,
        returned_jobs=1,
        results=[{"job_id": "job_a", "company": "Example"}],
    )
    upsert_profile_job_state(
        db_path, user_id="account", profile_id="user_001", job_id="job_a",
        state="saved", source_run_id=run["run_id"], feedback_label="saved",
    )
    with sqlite3.connect(db_path) as connection:
        connection.execute("ALTER TABLE recommendation_runs DROP COLUMN overview_json")
        connection.execute("PRAGMA user_version = 0")

    initialize_database(db_path)
    initialize_database(db_path)
    with sqlite3.connect(db_path) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    assert get_recommendation_run(db_path, "user_001", run["run_id"], user_id="account") == run
    assert get_profile_job_state(db_path, "user_001", "job_a", user_id="account")["job_snapshot"] == run["results"][0]
    assert len(get_feedback_events(db_path, "user_001", user_id="account")) == 1


def test_create_recommendation_run_persists_suppress_similar_flag(tmp_path: Path) -> None:
    db_path = tmp_path / "internlens.db"
    create_profile(db_path, _profile_payload())

    run = create_recommendation_run(
        db_path,
        profile_id="user_001",
        jobs_dir="data/processed/jobs",
        top_k=5,
        eligible_only=False,
        applyable_only=True,
        suppress_similar_results=True,
        include_feedback=True,
        include_debug=False,
        reranking_applied=False,
        feedback_source=None,
        total_jobs_scored=12,
        returned_jobs=3,
        results=[
            {
                "job_id": "job_a",
                "company": "example",
                "title": "machine learning engineer intern",
                "location": "remote",
                "recommendation": "apply_now",
                "fit_level": "strong",
                "eligibility_status": "eligible",
                "summary": "Strong match for your profile.",
                "why_apply": ["Strong skill overlap"],
                "watchouts": [],
            }
        ],
    )

    listed_runs = list_recommendation_runs(db_path, "user_001")
    stored_run = get_recommendation_run(db_path, "user_001", run["run_id"])

    assert run["suppress_similar_results"] is True
    assert listed_runs[0]["suppress_similar_results"] is True
    assert stored_run is not None
    assert stored_run["suppress_similar_results"] is True


def test_profiles_are_scoped_by_user_id(tmp_path: Path) -> None:
    db_path = tmp_path / "internlens.db"
    first_profile = _profile_payload() | {"notes": "first user"}
    second_profile = _profile_payload() | {"notes": "second user"}

    create_profile(db_path, first_profile, user_id="cognito-sub-a")
    create_profile(db_path, second_profile, user_id="cognito-sub-b")

    first = get_profile(db_path, "user_001", user_id="cognito-sub-a")
    second = get_profile(db_path, "user_001", user_id="cognito-sub-b")

    assert first is not None
    assert first["user_id"] == "cognito-sub-a"
    assert first["notes"] == "first user"
    assert second is not None
    assert second["user_id"] == "cognito-sub-b"
    assert second["notes"] == "second user"
    assert get_profile(db_path, "user_001", user_id="missing-user") is None


def test_parallel_actions_only_sync_feedback_once(tmp_path: Path) -> None:
    db_path = tmp_path / "internlens.db"
    create_profile(db_path, _profile_payload())
    start = Barrier(4)

    def save():
        start.wait(timeout=5)
        return upsert_profile_job_state(
            db_path, profile_id="user_001", job_id="job_a", state="saved", feedback_label="saved"
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        requests = [pool.submit(save) for _ in range(4)]
        assert sum(request.result()["feedback_synced"] for request in requests) == 1
    assert len(get_feedback_events(db_path, "user_001")) == 1


def test_feedback_failure_rolls_back_job_transition(tmp_path: Path) -> None:
    db_path = tmp_path / "internlens.db"
    create_profile(db_path, _profile_payload())
    upsert_profile_job_state(db_path, profile_id="user_001", job_id="job_a", state="saved")
    with sqlite3.connect(db_path) as connection:
        connection.execute("""
            CREATE TRIGGER reject_feedback BEFORE INSERT ON feedback_events
            BEGIN SELECT RAISE(ABORT, 'feedback failed'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="feedback failed"):
        upsert_profile_job_state(
            db_path, profile_id="user_001", job_id="job_a", state="applied", feedback_label="applied"
        )
    assert get_profile_job_state(db_path, "user_001", "job_a")["state"] == "saved"
    assert get_feedback_events(db_path, "user_001") == []
