from datetime import datetime, timezone

import httpx
import pytest

from src.ingestion.ashby_client import fetch_ashby_jobs, normalize_ashby_job
from src.ingestion.snapshot_store import save_job_snapshot
from src.preprocessing.job_parser import is_job_expired, load_job_posting


POSTING = {
    "id": "job-42",
    "isListed": True,
    "title": "Summer 2027 Intern",
    "jobUrl": "https://jobs.ashbyhq.com/Example-AI/job-42",
    "applyUrl": "https://jobs.ashbyhq.com/Example-AI/job-42/application",
    "employmentType": "Intern",
    "publishedAt": "2026-12-05T20:00:00-08:00",
    "descriptionPlain": (
        "Build a reporting tool.\nWHAT YOU’LL NEED:\n - Python\n - SQL\n"
        "NICE TO HAVES\n - React\nCompensation\n - Bonus\nNo visa sponsorship."
    ),
}


def normalize(**overrides):
    return normalize_ashby_job(
        {**POSTING, **overrides},
        board="example-ai", company_name="Example AI", fetched_at="2026-12-10T00:00:00Z",
    )


def mock_board(monkeypatch, handler):
    client = httpx.Client
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client(transport=transport, **kwargs))


def test_fetch_only_listed_jobs_and_retry_an_unavailable_board(monkeypatch):
    requests = []

    def response(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"jobs": [POSTING, {"isListed": False}]})

    mock_board(monkeypatch, response)
    assert fetch_ashby_jobs("example-ai", timeout=3) == [POSTING]
    assert len(requests) == 2
    assert str(requests[0].url) == "https://api.ashbyhq.com/posting-api/job-board/example-ai"


@pytest.mark.parametrize("payload", [
    [], {}, {"jobs": None}, {"jobs": [POSTING, "bad data"]}, {"jobs": [{}]},
    {"jobs": [POSTING | {"isListed": "true"}]},
    {"jobs": [POSTING | {"title": "  "}]},
    {"jobs": [POSTING | {"id": "another-posting"}]},
    {"jobs": [POSTING | {"jobUrl": "https://jobs.ashbyhq.com/another-company/job-42"}]},
])
def test_malformed_response_must_not_resemble_an_empty_or_partial_board(monkeypatch, payload):
    mock_board(monkeypatch, lambda request: httpx.Response(200, json=payload))
    with pytest.raises(ValueError):
        fetch_ashby_jobs("example-ai")


def test_reject_invalid_board_and_unlisted_posting():
    with pytest.raises(ValueError, match="board"):
        fetch_ashby_jobs("../other")
    with pytest.raises(ValueError, match="board"):
        fetch_ashby_jobs("example.ai")
    with pytest.raises(ValueError, match="unlisted"):
        normalize(isListed=False)


def test_ashby_preserves_recruiting_fields_through_snapshot_and_loader(tmp_path):
    job = normalize(
        department="Product", team="Data", workplaceType="Hybrid", isRemote=True,
        location="Hybrid - Denver", secondaryLocations=[
            {"location": "Denver"}, {"location": "San Francisco"},
            {"address": {"addressLocality": "New York", "addressRegion": "NY"}},
            {"address": {"postalAddress": {"addressCountry": "Canada"}}},
        ],
    )
    output = tmp_path / "data/processed/jobs/ashby/example-ai"
    [path] = save_job_snapshot(output, [job], project_root=tmp_path)
    loaded = load_job_posting(path)
    assert loaded["job_id"] == "ashby_example-ai_job-42"
    assert loaded["source_job_id"] == "job-42"
    assert loaded["source"] == "ashby"
    assert loaded["company"] == "Example AI"
    assert loaded["team"] == "Data"
    assert loaded["department"] == "Product"
    assert loaded["employment_type"] == "Intern"
    assert loaded["source_url"] == POSTING["jobUrl"]
    assert loaded["application_url"] == POSTING["applyUrl"]
    assert loaded["posting_date"] == "2026-12-06"
    assert loaded["location"] == "Denver | San Francisco | New York, NY | Canada"
    assert loaded["remote_status"] == "hybrid"
    assert loaded["description"] == POSTING["descriptionPlain"]
    assert loaded["min_qualifications"] == "Python\nSQL"
    assert loaded["preferred_qualifications"] == "React"
    assert "No visa sponsorship" in loaded["sponsorship_info"]


def test_use_documented_url_and_structured_addresses_when_optional_fields_are_absent():
    job = normalize(
        id=None, descriptionPlain=None, applyUrl="https://other.example/apply",
        location="Remote", address={"postalAddress": {"addressCountry": "Canada"}},
        descriptionHtml="<p>Build reporting tools</p><strong>Qualifications</strong><ul><li>SQL</li></ul>",
    )
    assert job["source_job_id"] == "job-42"
    assert job["location"] == "Canada"
    assert job["remote_status"] == "remote"
    assert job["min_qualifications"] == "SQL"
    assert job["application_url"] == POSTING["jobUrl"]
    assert normalize(isRemote=True)["remote_status"] == ""


def test_deadline_shortens_but_never_extends_the_verification_window():
    job = normalize(applicationDeadline="2026-12-11T16:00:00-08:00")
    assert job["expires_at"] == "2026-12-12T00:00:00+00:00"
    assert is_job_expired(job, now=datetime(2026, 12, 12, tzinfo=timezone.utc))
    assert normalize(applicationDeadlineAt="2027-01-12T00:00:00Z")["expires_at"] == "2026-12-17T00:00:00+00:00"
    assert normalize(applicationDeadline="2026-12-10")["expires_at"] == "2026-12-11T00:00:00+00:00"
