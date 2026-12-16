from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

import src.ingestion.lever_client as lever_client

from src.ingestion.lever_client import (
    _build_request_url,
    fetch_lever_postings,
    normalize_lever_posting,
    save_processed_lever_postings,
    save_raw_lever_snapshot,
)


def test_build_request_url_appends_mode_json() -> None:
    # The request URL should include the site name and JSON mode flag.
    url = _build_request_url("rws")
    assert url == "https://api.lever.co/v0/postings/rws?mode=json"


@pytest.fixture
def lever_transport(monkeypatch):
    original_client = httpx.Client
    payload = [{"id": str(index), "text": f"Intern {index}"} for index in range(5)] + ["invalid item"]
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    monkeypatch.setattr(lever_client.httpx, "Client", lambda **kwargs: original_client(transport=transport, **kwargs))


def test_fetch_lever_postings_returns_list(lever_transport) -> None:
    # Unit tests must not depend on a changing public board or network access.
    jobs = fetch_lever_postings("rws", limit=3, timeout=60)

    assert isinstance(jobs, list)
    assert len(jobs) == 3


def test_fetch_lever_postings_items_are_dicts_when_present(lever_transport) -> None:
    # Each returned posting should be a dictionary when results exist.
    jobs = fetch_lever_postings("rws", limit=3, timeout=60)

    assert all(isinstance(job, dict) for job in jobs)
    assert jobs[0]["id"] == "0"


def test_normalize_lever_posting_maps_core_fields() -> None:
    # Verify that the main Lever fields are mapped into InternLens fields.
    posting = {
        "id": "abc123",
        "text": "AI Data Specialist",
        "descriptionPlain": "Remote AI data work.",
        "createdAt": 1741982801320,
        "hostedUrl": "https://jobs.lever.co/example/abc123",
        "applyUrl": "https://jobs.lever.co/example/abc123/apply",
        "workplaceType": "remote",
        "categories": {
            "commitment": "Temporary/Contract",
            "department": "RWS",
            "location": "Florida",
            "team": "TrainAI",
        },
    }

    fetched_at = datetime(2026, 5, 12, 12, 0, tzinfo=timezone.utc)
    normalized = normalize_lever_posting(posting, "rws", fetched_at=fetched_at, freshness_days=10)

    assert normalized["job_id"] == "lever_rws_abc123"
    assert normalized["source"] == "lever"
    assert normalized["source_site"] == "rws"
    assert normalized["source_job_id"] == "abc123"
    assert normalized["company"] == "rws"
    assert normalized["department"] == "RWS"
    assert normalized["title"] == "AI Data Specialist"
    assert normalized["location"] == "Florida"
    assert normalized["description"] == "Remote AI data work."
    assert normalized["employment_type"] == "Temporary/Contract"
    assert normalized["remote_status"] == "remote"
    assert normalized["source_url"] == "https://jobs.lever.co/example/abc123"
    assert normalized["application_url"] == "https://jobs.lever.co/example/abc123/apply"
    assert normalized["team"] == "TrainAI"
    assert normalized["fetched_at"] == "2026-05-12T12:00:00+00:00"
    assert normalized["expires_at"] == "2026-05-22T12:00:00+00:00"
    assert normalized["freshness_days"] == 10


def test_normalize_lever_posting_extracts_required_and_preferred_qualifications_from_description() -> None:
    # Verify that qualification bullets can be separated from description text.
    posting = {
        "id": "abc123",
        "text": "AI Data Specialist",
        "descriptionPlain": (
            "Help Shape the Future of AI\\n"
            "What we're looking for:\\n"
            "- English Proficiency: Fluent or advanced proficiency in English\\n"
            "- AI & Data Capabilities (Preferred): Experience in machine learning tasks\\n"
            "What We Offer\\n"
            "- Flexible schedule\\n"
        ),
        "createdAt": 1741982801320,
        "hostedUrl": "https://jobs.lever.co/example/abc123",
        "applyUrl": "https://jobs.lever.co/example/abc123/apply",
        "workplaceType": "remote",
        "categories": {
            "commitment": "Temporary/Contract",
            "department": "RWS",
            "location": "Florida",
            "team": "TrainAI",
        },
    }

    normalized = normalize_lever_posting(posting, "rws")

    assert "English Proficiency" in normalized["min_qualifications"]
    assert "AI & Data Capabilities" in normalized["preferred_qualifications"]


def test_save_raw_lever_snapshot_writes_json_file(tmp_path: Path) -> None:
    # Saving a raw snapshot should create one JSON file under the raw data directory.
    postings = [
        {"id": "job_123", "text": "Example Job"},
        {"id": "job_456", "text": "Another Job"},
    ]

    output_path = save_raw_lever_snapshot(
        "rws",
        postings,
        project_root=tmp_path,
    )

    assert output_path.exists()
    assert output_path.suffix == ".json"
    assert "data" in str(output_path)
    assert "raw" in str(output_path)
    assert "lever" in str(output_path)
    assert "rws" in str(output_path)


def test_save_processed_lever_postings_writes_normalized_files(tmp_path: Path) -> None:
    # Verify that each posting is normalized and saved as one processed JSON file.
    postings = [
        {
            "id": "abc123",
            "text": "AI Data Specialist",
            "descriptionPlain": "Remote AI data work.",
            "createdAt": 1741982801320,
            "hostedUrl": "https://jobs.lever.co/example/abc123",
            "applyUrl": "https://jobs.lever.co/example/abc123/apply",
            "workplaceType": "remote",
            "categories": {
                "commitment": "Temporary/Contract",
                "department": "RWS",
                "location": "Florida",
                "team": "TrainAI",
            },
        },
        {
            "id": "def456",
            "text": "ML Annotator",
            "descriptionPlain": "Annotation work.",
            "createdAt": 1741982801320,
            "hostedUrl": "https://jobs.lever.co/example/def456",
            "applyUrl": "https://jobs.lever.co/example/def456/apply",
            "workplaceType": "remote",
            "categories": {
                "commitment": "Part-time",
                "department": "RWS",
                "location": "Alabama",
                "team": "TrainAI",
            },
        },
    ]

    saved_paths = save_processed_lever_postings(
        "rws",
        postings,
        project_root=tmp_path,
    )

    assert len(saved_paths) == 2

    for path in saved_paths:
        assert path.exists()
        assert path.suffix == ".json"
        assert "lever" in str(path)
        assert "rws" in str(path)

    with saved_paths[0].open("r", encoding="utf-8") as f:
        payload = json.load(f)

    assert payload["source"] == "lever"
    assert payload["source_site"] == "rws"
    assert payload["job_id"].startswith("lever_rws_")
    assert "fetched_at" in payload
    assert "expires_at" in payload
    assert payload["freshness_days"] == 7


def test_save_processed_lever_postings_removes_stale_files(tmp_path: Path) -> None:
    stale_dir = tmp_path / "data" / "processed" / "jobs" / "lever" / "rws"
    stale_dir.mkdir(parents=True)
    stale_file = stale_dir / "lever_rws_closed.json"
    stale_file.write_text('{"job_id": "lever_rws_closed"}', encoding="utf-8")

    save_processed_lever_postings(
        "rws",
        [
            {
                "id": "abc123",
                "text": "AI Data Specialist",
                "descriptionPlain": "Remote AI data work.",
                "createdAt": 1741982801320,
                "hostedUrl": "https://jobs.lever.co/example/abc123",
                "applyUrl": "https://jobs.lever.co/example/abc123/apply",
                "workplaceType": "remote",
                "categories": {
                    "commitment": "Temporary/Contract",
                    "department": "RWS",
                    "location": "Florida",
                    "team": "TrainAI",
                },
            }
        ],
        project_root=tmp_path,
    )

    assert not stale_file.exists()
    assert (stale_dir / "lever_rws_abc123.json").exists()


def test_lever_preserves_secondary_locations_without_duplicates() -> None:
    posting = {
        "categories": {"location": "Austin, TX", "allLocations": ["Austin, TX ", None, {}, "London", "LONDON"]},
        "workplaceType": "On-site",
        "country": "US",
    }
    result = normalize_lever_posting(posting, "example")
    assert result["location"] == "Austin, TX | London"
    assert result["remote_status"] == "onsite"


def test_lever_falls_back_to_country_and_recognizes_remote_location_label() -> None:
    posting = {"categories": {"location": "Remote", "allLocations": "bad data"}, "country": "GB"}
    result = normalize_lever_posting(posting, "example")
    assert result["location"] == "GB"
    assert result["remote_status"] == "remote"


def test_lever_lists_preserve_sections_and_sponsorship_restrictions() -> None:
    posting = {
        "lists": [
            {"text": "What We Value", "content": "<li>Experience with SQL</li>"},
            {"text": "What We Require", "content": "<li><b>Python</b> &amp; Java</li><li>No sponsorship</li>"},
            {"text": "Our Must Haves...", "contentPlain": "Bachelor's degree"},
            {"text": "Benefits", "contentPlain": "Snacks"},
        ],
    }
    normalized = normalize_lever_posting(posting, "example")
    assert normalized["min_qualifications"] == "- Python & Java\n- No sponsorship\n\nBachelor's degree"
    assert normalized["preferred_qualifications"] == "- Experience with SQL"
    assert "No sponsorship" in normalized["sponsorship_info"]


def test_lever_plain_sections_fill_missing_structured_fields() -> None:
    posting = {
        "descriptionPlain": (
            "Requirements:\n• Python\n- SQL\nPreferred qualifications:\n"
            "* Go\n* Java\nBenefits:\n- Lunch"
        ),
        "lists": [{"text": "What We Require", "contentPlain": "Python, SQL and R"}],
    }
    normalized = normalize_lever_posting(posting, "example")
    assert normalized["min_qualifications"] == "Python, SQL and R"
    assert normalized["preferred_qualifications"] == "Go\nJava"


def test_lever_falls_back_to_html_when_plain_fields_are_empty() -> None:
    posting = {
        "descriptionPlain": " ",
        "descriptionBody": "<h2>Requirements</h2><ul><li>Python</li></ul>",
    }
    normalized = normalize_lever_posting(posting, "example")
    assert normalized["min_qualifications"] == "Python"
    assert normalized["description"] == "Requirements\n- Python"

@pytest.mark.parametrize("payload", [[None, 30]])
def test_lever_unreadable_board_is_not_a_confirmed_closure(monkeypatch, payload):
    monkeypatch.setattr("src.ingestion.lever_client.get_json_with_retry", lambda *a, **kw: payload)
    with pytest.raises(ValueError):
        fetch_lever_postings("demo")
