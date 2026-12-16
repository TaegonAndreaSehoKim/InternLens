from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import src.api.app as api_app
from src.api.settings import (
    DEFAULT_CORS_ORIGINS,
    SAMPLE_PROFILE,
    default_jobs_dir,
    env_list,
    env_value,
    resolve_jobs_directory,
    resolve_project_path,
)


@pytest.mark.parametrize("jobs,report", [(False, False), (True, False), (False, True), (True, True)])
def test_default_corpus_requires_both_jobs_and_publication_report(tmp_path: Path, jobs: bool, report: bool) -> None:
    acquired = tmp_path / "data/acquired"
    acquired.mkdir(parents=True)
    if jobs:
        (acquired / "jobs").mkdir()
    if report:
        (acquired / "report.json").write_text("{}", encoding="utf-8")
    expected = "data/acquired/jobs" if jobs and report else "data/processed/jobs"
    assert default_jobs_dir(tmp_path) == expected


def test_env_list_uses_default_when_unset(monkeypatch) -> None:
    monkeypatch.delenv("INTERNLENS_CORS_ORIGINS", raising=False)

    assert env_list("INTERNLENS_CORS_ORIGINS", DEFAULT_CORS_ORIGINS) == DEFAULT_CORS_ORIGINS


def test_env_list_parses_comma_separated_values(monkeypatch) -> None:
    monkeypatch.setenv("INTERNLENS_CORS_ORIGINS", "https://demo.example.com, http://localhost:5173 ,,")

    assert env_list("INTERNLENS_CORS_ORIGINS", DEFAULT_CORS_ORIGINS) == [
        "https://demo.example.com",
        "http://localhost:5173",
    ]


def test_env_value_trims_and_falls_back(monkeypatch) -> None:
    monkeypatch.setenv("INTERNLENS_JOBS_DIR", "  data/sample_jobs  ")
    assert env_value("INTERNLENS_JOBS_DIR", "data/processed/jobs") == "data/sample_jobs"

    monkeypatch.setenv("INTERNLENS_JOBS_DIR", "   ")
    assert env_value("INTERNLENS_JOBS_DIR", "data/processed/jobs") == "data/processed/jobs"


def test_resolve_project_path_supports_relative_and_absolute_paths(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    absolute_path = tmp_path / "data" / "internlens.db"

    assert resolve_project_path(project_root, "data/processed/jobs") == project_root / "data" / "processed" / "jobs"
    assert resolve_project_path(project_root, absolute_path) == absolute_path


def test_database_path_can_be_configured_with_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("INTERNLENS_DB_PATH", str(tmp_path / "state" / "internlens.db"))

    assert api_app._database_path() == tmp_path / "state" / "internlens.db"


def test_http_corpus_resolution_supports_external_configured_roots_and_nested_sources(tmp_path: Path) -> None:
    project = tmp_path / "project"
    corpus = tmp_path / "configured"
    site = corpus / "lever" / "example"
    assert resolve_jobs_directory(project, str(site), str(corpus)) == site.resolve()
    assert resolve_jobs_directory(project, "data/sample_jobs", str(corpus)) == (project / "data/sample_jobs").resolve()
    with pytest.raises(FileNotFoundError):
        resolve_jobs_directory(project, str(corpus / ".." / "other"), str(corpus))


@pytest.mark.parametrize("field", ["profile_path", "feedback_path", "jobs_dir"])
def test_recommend_rejects_unconfigured_http_paths(tmp_path: Path, field: str) -> None:
    path = tmp_path / "unpublished.json"
    path.write_text("{}", encoding="utf-8")
    payload = {"profile_path": SAMPLE_PROFILE, "jobs_dir": "data/sample_jobs"}
    payload[field] = str(tmp_path if field == "jobs_dir" else path)
    response = TestClient(api_app.app).post("/recommend", json=payload)
    assert response.status_code == 404
    assert str(tmp_path) not in response.json()["detail"]


def test_job_detail_rejects_unconfigured_path_before_lookup(tmp_path: Path, monkeypatch) -> None:
    def unexpected_lookup(*args):
        pytest.fail("Attempted lookup outside the configured corpus")

    monkeypatch.setattr(api_app.job_index, "get", unexpected_lookup)
    response = TestClient(api_app.app).get("/jobs/example", params={"jobs_dir": str(tmp_path)})
    assert response.status_code == 404
    assert str(tmp_path) not in response.json()["detail"]


def test_unexpected_errors_do_not_expose_database_details(monkeypatch) -> None:
    def failing_lookup(*args, **kwargs):
        raise RuntimeError("internal database detail")

    monkeypatch.setattr(api_app, "get_profile", failing_lookup)
    response = TestClient(api_app.app, raise_server_exceptions=False).get("/me/profile")
    assert response.status_code == 500
    assert "internal database detail" not in response.json()["detail"]
