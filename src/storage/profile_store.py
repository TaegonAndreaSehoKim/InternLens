from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from src.timestamps import utc_now_iso


JOB_STATES = {"saved", "dismissed", "applied"}
DEFAULT_USER_ID = "local_user"
SCHEMA_VERSION = 1


def default_database_path(project_root: Path) -> Path:
    return project_root / "data" / "app" / "internlens.db"


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        if connection.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
            _upgrade_database(connection)
        with connection:
            yield connection


def _normalize_user_id(user_id: Optional[str] = None) -> str:
    normalized = str(user_id or DEFAULT_USER_ID).strip()
    return normalized or DEFAULT_USER_ID


def _table_exists(connection: sqlite3.Connection, table_name: str) -> bool:
    row = connection.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _table_columns(connection: sqlite3.Connection, table_name: str) -> set[str]:
    if not _table_exists(connection, table_name):
        return set()
    return {
        row["name"]
        for row in connection.execute(f"PRAGMA table_info({table_name})").fetchall()
    }


def _ensure_recommendation_run_schema(connection: sqlite3.Connection) -> None:
    # Add newly introduced recommendation run columns for existing databases.
    columns = _table_columns(connection, "recommendation_runs")
    if not columns:
        return

    if "overview_json" not in columns:
        connection.execute("ALTER TABLE recommendation_runs ADD COLUMN overview_json TEXT")

    if "suppress_similar_results" not in columns:
        connection.execute(
            """
            ALTER TABLE recommendation_runs
            ADD COLUMN suppress_similar_results INTEGER NOT NULL DEFAULT 0
            """
        )


def _create_user_scoped_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS profiles (
            user_id TEXT NOT NULL,
            profile_id TEXT NOT NULL,
            profile_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id, profile_id)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS feedback_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            profile_id TEXT NOT NULL,
            job_id TEXT NOT NULL,
            feedback_label TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id, profile_id) REFERENCES profiles(user_id, profile_id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS recommendation_runs (
            run_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            profile_id TEXT NOT NULL,
            jobs_dir TEXT NOT NULL,
            top_k INTEGER NOT NULL,
            eligible_only INTEGER NOT NULL,
            applyable_only INTEGER NOT NULL,
            suppress_similar_results INTEGER NOT NULL DEFAULT 0,
            include_feedback INTEGER NOT NULL,
            include_debug INTEGER NOT NULL,
            reranking_applied INTEGER NOT NULL,
            feedback_source TEXT,
            total_jobs_scored INTEGER NOT NULL,
            returned_jobs INTEGER NOT NULL,
            overview_json TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id, profile_id) REFERENCES profiles(user_id, profile_id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS recommendation_run_results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id TEXT NOT NULL,
            rank_index INTEGER NOT NULL,
            result_json TEXT NOT NULL,
            FOREIGN KEY(run_id) REFERENCES recommendation_runs(run_id) ON DELETE CASCADE
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS profile_job_states (
            user_id TEXT NOT NULL,
            profile_id TEXT NOT NULL,
            job_id TEXT NOT NULL,
            state TEXT NOT NULL,
            source_run_id TEXT,
            snapshot_json TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id, profile_id, job_id),
            FOREIGN KEY(user_id, profile_id) REFERENCES profiles(user_id, profile_id) ON DELETE CASCADE,
            FOREIGN KEY(source_run_id) REFERENCES recommendation_runs(run_id) ON DELETE SET NULL
        )
        """
    )


def _migrate_legacy_profile_schema(connection: sqlite3.Connection) -> None:
    if not _table_exists(connection, "profiles"):
        if _table_exists(connection, "recommendation_runs") and "user_id" not in _table_columns(
            connection, "recommendation_runs"
        ):
            for table_name in ("recommendation_run_results", "recommendation_runs"):
                if _table_exists(connection, table_name):
                    connection.execute(f"ALTER TABLE {table_name} RENAME TO {table_name}_legacy_user_scope")
            _create_user_scoped_schema(connection)
            for table_name in ("recommendation_run_results", "recommendation_runs"):
                legacy_name = f"{table_name}_legacy_user_scope"
                if _table_exists(connection, legacy_name):
                    connection.execute(f"DROP TABLE {legacy_name}")
        return

    if "user_id" in _table_columns(connection, "profiles"):
        return

    _ensure_recommendation_run_schema(connection)
    legacy_tables = [
        "profile_job_states",
        "recommendation_run_results",
        "recommendation_runs",
        "feedback_events",
        "profiles",
    ]
    for table_name in legacy_tables:
        if _table_exists(connection, table_name):
            connection.execute(f"ALTER TABLE {table_name} RENAME TO {table_name}_legacy_user_scope")

    _create_user_scoped_schema(connection)

    connection.execute(
        """
        INSERT INTO profiles (user_id, profile_id, profile_json, created_at, updated_at)
        SELECT ?, profile_id, profile_json, created_at, updated_at
        FROM profiles_legacy_user_scope
        """,
        (DEFAULT_USER_ID,),
    )

    if _table_exists(connection, "feedback_events_legacy_user_scope"):
        connection.execute(
            """
            INSERT INTO feedback_events (id, user_id, profile_id, job_id, feedback_label, created_at)
            SELECT id, ?, profile_id, job_id, feedback_label, created_at
            FROM feedback_events_legacy_user_scope
            """,
            (DEFAULT_USER_ID,),
        )

    if _table_exists(connection, "recommendation_runs_legacy_user_scope"):
        connection.execute(
            """
            INSERT INTO recommendation_runs (
                run_id,
                user_id,
                profile_id,
                jobs_dir,
                top_k,
                eligible_only,
                applyable_only,
                suppress_similar_results,
                include_feedback,
                include_debug,
                reranking_applied,
                feedback_source,
                total_jobs_scored,
                returned_jobs,
                created_at
            )
            SELECT
                run_id,
                ?,
                profile_id,
                jobs_dir,
                top_k,
                eligible_only,
                applyable_only,
                suppress_similar_results,
                include_feedback,
                include_debug,
                reranking_applied,
                feedback_source,
                total_jobs_scored,
                returned_jobs,
                created_at
            FROM recommendation_runs_legacy_user_scope
            """,
            (DEFAULT_USER_ID,),
        )

    if _table_exists(connection, "recommendation_run_results_legacy_user_scope"):
        connection.execute(
            """
            INSERT INTO recommendation_run_results (id, run_id, rank_index, result_json)
            SELECT id, run_id, rank_index, result_json
            FROM recommendation_run_results_legacy_user_scope
            """
        )

    if _table_exists(connection, "profile_job_states_legacy_user_scope"):
        connection.execute(
            """
            INSERT INTO profile_job_states (
                user_id,
                profile_id,
                job_id,
                state,
                source_run_id,
                snapshot_json,
                created_at,
                updated_at
            )
            SELECT
                ?,
                profile_id,
                job_id,
                state,
                source_run_id,
                snapshot_json,
                created_at,
                updated_at
            FROM profile_job_states_legacy_user_scope
            """,
            (DEFAULT_USER_ID,),
        )

    for table_name in legacy_tables:
        legacy_name = f"{table_name}_legacy_user_scope"
        if _table_exists(connection, legacy_name):
            connection.execute(f"DROP TABLE {legacy_name}")


def _upgrade_database(connection: sqlite3.Connection) -> None:
    # Recheck under the write lock in case another worker just migrated this file.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        if connection.execute("PRAGMA user_version").fetchone()[0] >= SCHEMA_VERSION:
            return
        _migrate_legacy_profile_schema(connection)
        _create_user_scoped_schema(connection)
        _ensure_recommendation_run_schema(connection)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS run_results_by_rank "
            "ON recommendation_run_results(run_id, rank_index)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS runs_by_profile "
            "ON recommendation_runs(user_id, profile_id, created_at DESC)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS feedback_by_profile ON feedback_events(user_id, profile_id, id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS jobs_by_state "
            "ON profile_job_states(user_id, profile_id, state, updated_at DESC, job_id)"
        )
        connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def initialize_database(db_path: Path) -> None:
    """Create or upgrade a database explicitly, before the first application query."""
    with _connect(db_path):
        pass


def _profile_payload_for_storage(profile: Dict[str, Any]) -> Dict[str, Any]:
    majors = list(profile.get("majors", []))
    v4 = profile.get("ranking_version") == "v4"
    if not majors and not v4:
        majors = [profile.get("major", "other") or "other"]

    payload = {
        "profile_id": profile["profile_id"],
        "resume_text": profile["resume_text"],
        "degree_level": profile["degree_level"],
        "major": majors[0] if majors else profile.get("major", ""),
        "majors": majors,
        "grad_date": profile["grad_date"],
        "preferred_roles": list(profile.get("preferred_roles", [])),
        "preferred_locations": list(profile.get("preferred_locations", [])),
        "target_industries": list(profile.get("target_industries", [])),
        "sponsorship_need": bool(profile["sponsorship_need"]),
        "extracted_skills": list(profile.get("extracted_skills", [])),
        "years_of_experience": int(profile.get("years_of_experience", 0)),
        "notes": str(profile.get("notes", "")),
        "projects": list(profile.get("projects", [])),
        "target_term": profile.get("target_term", ""),
        "available_weeks": profile.get("available_weeks"),
        "authorized_countries": list(profile.get("authorized_countries", [])),
        "prior_internship": profile.get("prior_internship"),
    }
    if v4:
        payload.update(
            ranking_version="v4",
            sponsorship_status=profile["sponsorship_status"],
            include_adjacent=profile["include_adjacent"],
            strict_term=profile["strict_term"],
            target_role_ids=list(profile["target_role_ids"]),
        )
    return payload


class ProfileNotFound(ValueError):
    """The current user has no profile with the requested identifier."""


def _require_profile(connection: sqlite3.Connection, owner_id: str, profile_id: str) -> None:
    row = connection.execute(
        "SELECT 1 FROM profiles WHERE user_id = ? AND profile_id = ?",
        (owner_id, profile_id),
    ).fetchone()
    if row is None:
        raise ProfileNotFound(f"Profile not found: {profile_id}")


def create_profile(db_path: Path, profile: Dict[str, Any], *, user_id: Optional[str] = None) -> Dict[str, Any]:
    owner_id = _normalize_user_id(user_id)
    now = utc_now_iso()
    serialized = json.dumps(_profile_payload_for_storage(profile), ensure_ascii=False)

    try:
        with _connect(db_path) as connection:
            connection.execute(
                """
                INSERT INTO profiles (user_id, profile_id, profile_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (owner_id, profile["profile_id"], serialized, now, now),
            )
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Profile already exists: {profile['profile_id']}") from exc

    created = get_profile(db_path, profile["profile_id"], user_id=owner_id)
    if created is None:
        raise ValueError(f"Profile could not be loaded after creation: {profile['profile_id']}")
    return created


def get_profile(db_path: Path, profile_id: str, *, user_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    owner_id = _normalize_user_id(user_id)
    with _connect(db_path) as connection:
        row = connection.execute(
            """
            SELECT user_id, profile_id, profile_json, created_at, updated_at
            FROM profiles
            WHERE user_id = ? AND profile_id = ?
            """,
            (owner_id, profile_id),
        ).fetchone()

    if row is None:
        return None

    payload = json.loads(row["profile_json"])
    payload["user_id"] = row["user_id"]
    payload["created_at"] = row["created_at"]
    payload["updated_at"] = row["updated_at"]
    return payload


def update_profile(db_path: Path, profile: Dict[str, Any], *, user_id: Optional[str] = None) -> Dict[str, Any]:
    owner_id = _normalize_user_id(user_id)
    existing = get_profile(db_path, profile["profile_id"], user_id=owner_id)
    if existing is None:
        raise ValueError(f"Profile not found: {profile['profile_id']}")

    created_at = existing["created_at"]
    updated_at = utc_now_iso()
    serialized = json.dumps(_profile_payload_for_storage(profile), ensure_ascii=False)

    with _connect(db_path) as connection:
        connection.execute(
            """
            UPDATE profiles
            SET profile_json = ?, updated_at = ?
            WHERE user_id = ? AND profile_id = ?
            """,
            (serialized, updated_at, owner_id, profile["profile_id"]),
        )

    updated = get_profile(db_path, profile["profile_id"], user_id=owner_id)
    if updated is None:
        raise ValueError(f"Profile could not be loaded after update: {profile['profile_id']}")
    updated["created_at"] = created_at
    return updated


def add_feedback_events(
    db_path: Path,
    profile_id: str,
    events: List[Dict[str, Any]],
    *,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    owner_id = _normalize_user_id(user_id)

    now = utc_now_iso()
    with _connect(db_path) as connection:
        _require_profile(connection, owner_id, profile_id)
        connection.executemany(
            """
            INSERT INTO feedback_events (user_id, profile_id, job_id, feedback_label, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (owner_id, profile_id, event["job_id"], event["feedback_label"], now)
                for event in events
            ],
        )

    return get_feedback_events(db_path, profile_id, user_id=owner_id)


def get_feedback_events(db_path: Path, profile_id: str, *, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    owner_id = _normalize_user_id(user_id)
    with _connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT job_id, feedback_label, created_at
            FROM feedback_events
            WHERE user_id = ? AND profile_id = ?
            ORDER BY id ASC
            """,
            (owner_id, profile_id),
        ).fetchall()

    return [
        {
            "job_id": row["job_id"],
            "feedback_label": row["feedback_label"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def create_recommendation_run(
    db_path: Path,
    *,
    profile_id: str,
    user_id: Optional[str] = None,
    jobs_dir: str,
    top_k: int,
    eligible_only: bool,
    applyable_only: bool,
    suppress_similar_results: bool,
    include_feedback: bool,
    include_debug: bool,
    reranking_applied: bool,
    feedback_source: Optional[str],
    total_jobs_scored: int,
    returned_jobs: int,
    results: List[Dict[str, Any]],
    overview: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    owner_id = _normalize_user_id(user_id)

    run_id = f"run_{uuid.uuid4().hex}"
    created_at = utc_now_iso()

    with _connect(db_path) as connection:
        _require_profile(connection, owner_id, profile_id)
        connection.execute(
            """
            INSERT INTO recommendation_runs (
                run_id,
                user_id,
                profile_id,
                jobs_dir,
                top_k,
                eligible_only,
                applyable_only,
                suppress_similar_results,
                include_feedback,
                include_debug,
                reranking_applied,
                feedback_source,
                total_jobs_scored,
                returned_jobs,
                overview_json,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                owner_id,
                profile_id,
                jobs_dir,
                top_k,
                int(eligible_only),
                int(applyable_only),
                int(suppress_similar_results),
                int(include_feedback),
                int(include_debug),
                int(reranking_applied),
                feedback_source,
                total_jobs_scored,
                returned_jobs,
                json.dumps(overview, ensure_ascii=False) if overview is not None else None,
                created_at,
            ),
        )
        connection.executemany(
            """
            INSERT INTO recommendation_run_results (run_id, rank_index, result_json)
            VALUES (?, ?, ?)
            """,
            [
                (run_id, index, json.dumps(result, ensure_ascii=False))
                for index, result in enumerate(results, start=1)
            ],
        )

        row = connection.execute("SELECT * FROM recommendation_runs WHERE run_id = ?", (run_id,)).fetchone()
        return _run_summary(row) | {"overview": overview, "results": results}


def _run_summary(row: sqlite3.Row) -> Dict[str, Any]:
    summary = dict(row)
    summary.pop("overview_json", None)
    for field in (
        "eligible_only", "applyable_only", "suppress_similar_results",
        "include_feedback", "include_debug", "reranking_applied",
    ):
        summary[field] = bool(summary[field])
    return summary


def _read_runs(
    connection: sqlite3.Connection, owner_id: str, profile_id: str, limit: int = -1,
) -> List[Dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT * FROM recommendation_runs
        WHERE user_id = ? AND profile_id = ?
        ORDER BY created_at DESC, rowid DESC
        LIMIT ?
        """,
        (owner_id, profile_id, limit),
    )
    return [_run_summary(row) for row in rows]


def list_recommendation_runs(db_path: Path, profile_id: str, *, user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with _connect(db_path) as connection:
        return _read_runs(connection, _normalize_user_id(user_id), profile_id)


def get_recommendation_run(
    db_path: Path,
    profile_id: str,
    run_id: str,
    *,
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    owner_id = _normalize_user_id(user_id)
    with _connect(db_path) as connection:
        run_row = connection.execute(
            """
            SELECT * FROM recommendation_runs
            WHERE user_id = ? AND profile_id = ? AND run_id = ?
            """,
            (owner_id, profile_id, run_id),
        ).fetchone()

        if run_row is None:
            return None

        result_rows = connection.execute(
            """
            SELECT rank_index, result_json
            FROM recommendation_run_results
            WHERE run_id = ?
            ORDER BY rank_index ASC
            """,
            (run_id,),
        ).fetchall()

    return _run_summary(run_row) | {
        "overview": json.loads(run_row["overview_json"]) if run_row["overview_json"] else None,
        "results": [json.loads(row["result_json"]) for row in result_rows],
    }


def _job_state_payload(row: sqlite3.Row) -> Dict[str, Any]:
    payload = dict(row)
    snapshot = payload.pop("snapshot_json")
    payload["job_snapshot"] = json.loads(snapshot) if snapshot else None
    return payload


def _snapshot_for_job(
    connection: sqlite3.Connection,
    owner_id: str,
    profile_id: str,
    run_id: str,
    job_id: str,
) -> str:
    run = connection.execute(
        "SELECT 1 FROM recommendation_runs WHERE user_id = ? AND profile_id = ? AND run_id = ?",
        (owner_id, profile_id, run_id),
    ).fetchone()
    if run is None:
        raise ValueError(f"Recommendation run not found: {run_id}")
    rows = connection.execute(
        "SELECT result_json FROM recommendation_run_results WHERE run_id = ? ORDER BY rank_index",
        (run_id,),
    )
    for row in rows:
        if json.loads(row["result_json"]).get("job_id") == job_id:
            return row["result_json"]
    raise ValueError(f"Job not found in recommendation run: {job_id}")


def upsert_profile_job_state(
    db_path: Path,
    *,
    profile_id: str,
    user_id: Optional[str] = None,
    job_id: str,
    state: str,
    source_run_id: Optional[str] = None,
    feedback_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Commit a state transition and its optional feedback as a single operation."""
    owner_id = _normalize_user_id(user_id)
    if state not in JOB_STATES:
        raise ValueError(f"Unsupported job state: {state}")

    with _connect(db_path) as connection:
        # Serialize retries before checking whether the state actually changed.
        connection.execute("BEGIN IMMEDIATE")
        _require_profile(connection, owner_id, profile_id)
        key = (owner_id, profile_id, job_id)
        existing = connection.execute(
            "SELECT * FROM profile_job_states WHERE user_id = ? AND profile_id = ? AND job_id = ?",
            key,
        ).fetchone()
        state_changed = existing is None or existing["state"] != state
        same_run = existing is not None and source_run_id in (None, existing["source_run_id"])
        if not state_changed and same_run:
            return _job_state_payload(existing) | {"feedback_synced": False}

        # An action from the dashboard can omit the run, even when the original
        # posting has since disappeared from the live corpus.
        snapshot_json = None
        if same_run:
            source_run_id = existing["source_run_id"]
            snapshot_json = existing["snapshot_json"]
        elif source_run_id is not None:
            snapshot_json = _snapshot_for_job(connection, owner_id, profile_id, source_run_id, job_id)

        now = utc_now_iso()
        connection.execute(
            """
            INSERT INTO profile_job_states (
                user_id, profile_id, job_id, state, source_run_id, snapshot_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, profile_id, job_id) DO UPDATE SET
                state = excluded.state,
                source_run_id = excluded.source_run_id,
                snapshot_json = excluded.snapshot_json,
                updated_at = excluded.updated_at
            """,
            (*key, state, source_run_id, snapshot_json, now, now),
        )
        sync_feedback = state_changed and feedback_label is not None
        if sync_feedback:
            connection.execute(
                """
                INSERT INTO feedback_events (user_id, profile_id, job_id, feedback_label, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (*key, feedback_label, now),
            )
        row = connection.execute(
            "SELECT * FROM profile_job_states WHERE user_id = ? AND profile_id = ? AND job_id = ?",
            key,
        ).fetchone()
        return _job_state_payload(row) | {"feedback_synced": sync_feedback}


def get_profile_job_state(
    db_path: Path,
    profile_id: str,
    job_id: str,
    *,
    user_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    with _connect(db_path) as connection:
        row = connection.execute(
            "SELECT * FROM profile_job_states WHERE user_id = ? AND profile_id = ? AND job_id = ?",
            (_normalize_user_id(user_id), profile_id, job_id),
        ).fetchone()
        return _job_state_payload(row) if row is not None else None


def list_profile_job_states(
    db_path: Path,
    profile_id: str,
    state: str,
    *,
    user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if state not in JOB_STATES:
        raise ValueError(f"Unsupported job state: {state}")
    with _connect(db_path) as connection:
        return _read_job_states(connection, _normalize_user_id(user_id), profile_id, state)


def _read_job_states(
    connection: sqlite3.Connection, owner_id: str, profile_id: str, state: str, limit: int = -1,
) -> List[Dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT * FROM profile_job_states
        WHERE user_id = ? AND profile_id = ? AND state = ?
        ORDER BY updated_at DESC, job_id ASC
        LIMIT ?
        """,
        (owner_id, profile_id, state, limit),
    )
    return [_job_state_payload(row) for row in rows]


@dataclass(frozen=True)
class ProfileHistory:
    profile_id: str
    run_count: int
    feedback_counts: Dict[str, int]
    state_counts: Dict[str, int]
    runs: List[Dict[str, Any]]
    feedback: List[Dict[str, Any]]
    jobs: Dict[str, List[Dict[str, Any]]]


def get_profile_history(
    db_path: Path, profile_id: str, *, user_id: Optional[str] = None, limit: int,
) -> ProfileHistory:
    """Read consistent totals and only the recent rows needed by the dashboard."""
    owner_id = _normalize_user_id(user_id)
    key = (owner_id, profile_id)
    with _connect(db_path) as connection:
        connection.execute("BEGIN")
        _require_profile(connection, owner_id, profile_id)
        run_count = connection.execute(
            "SELECT COUNT(*) FROM recommendation_runs WHERE user_id = ? AND profile_id = ?", key,
        ).fetchone()[0]
        feedback_counts = dict(connection.execute(
            """
            SELECT feedback_label, COUNT(*) FROM feedback_events
            WHERE user_id = ? AND profile_id = ? GROUP BY feedback_label
            """,
            key,
        ))
        state_counts = dict(connection.execute(
            """
            SELECT state, COUNT(*) FROM profile_job_states
            WHERE user_id = ? AND profile_id = ? GROUP BY state
            """,
            key,
        ))
        recent_feedback = connection.execute(
            """
            SELECT job_id, feedback_label, created_at FROM feedback_events
            WHERE user_id = ? AND profile_id = ? ORDER BY id DESC LIMIT ?
            """,
            (*key, limit),
        )
        return ProfileHistory(
            profile_id=profile_id,
            run_count=run_count,
            feedback_counts=feedback_counts,
            state_counts=state_counts,
            runs=_read_runs(connection, *key, limit),
            feedback=[dict(event) for event in recent_feedback],
            jobs={state: _read_job_states(connection, *key, state, limit) for state in JOB_STATES},
        )


def get_job_annotations(
    db_path: Path, profile_id: str, *, user_id: Optional[str] = None
) -> Dict[str, Dict[str, Any]]:
    """Read current state for a shortlist without decoding stored recommendation snapshots."""
    with _connect(db_path) as connection:
        rows = connection.execute(
            """
            SELECT job_id, state, source_run_id, updated_at
            FROM profile_job_states WHERE user_id = ? AND profile_id = ?
            """,
            (_normalize_user_id(user_id), profile_id),
        )
        return {row["job_id"]: dict(row) for row in rows}


def clear_profile_job_state(
    db_path: Path,
    profile_id: str,
    job_id: str,
    state: Optional[str] = None,
    *,
    user_id: Optional[str] = None,
) -> bool:
    if state is not None and state not in JOB_STATES:
        raise ValueError(f"Unsupported job state: {state}")
    with _connect(db_path) as connection:
        deleted = connection.execute(
            """
            DELETE FROM profile_job_states
            WHERE user_id = ? AND profile_id = ? AND job_id = ? AND (? IS NULL OR state = ?)
            """,
            (_normalize_user_id(user_id), profile_id, job_id, state, state),
        )
        return deleted.rowcount == 1
