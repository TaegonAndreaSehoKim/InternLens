from contextlib import contextmanager

import httpx
import pytest

from src.discovery import internship_feed


POSTING_ID = "11111111-2222-3333-4444-555555555555"
LEVER = f"https://jobs.lever.co/Acme/{POSTING_ID}"
ASHBY = f"https://jobs.ashbyhq.com/acme/{POSTING_ID}"
GREENHOUSE = "https://job-boards.greenhouse.io/example_co/jobs/12345"


def listing(url=GREENHOUSE, **changes):
    return {
        "active": True,
        "is_visible": True,
        "company_name": "  Example   Corp  ",
        "date_posted": 100,
        "url": url,
        **changes,
    }


def test_only_official_job_paths_contribute_to_ranked_board_counts():
    rows = [
        listing(GREENHOUSE + "?source=foo"),
        listing("https://boards.greenhouse.io/example_co/jobs/12345/"),
        listing("https://boards.greenhouse.io/example_co/jobs/456"),
        listing(LEVER, company_name="Acme", date_posted=200),
        listing(LEVER.lower() + "/apply?ref=job", company_name="Old name"),
        listing(ASHBY + "/application", company_name="Acme", date_posted=150),
        listing(ASHBY, company_name="Acme"),
    ]
    expected = [
        {"provider": "greenhouse", "board": "example_co", "company_name": "Example Corp",
         "count": 2, "data_internship": False},
        {"provider": "lever", "board": "Acme", "company_name": "Acme", "count": 1, "data_internship": False},
        {"provider": "ashby", "board": "acme", "company_name": "Acme", "count": 1, "data_internship": False},
    ]
    assert internship_feed._board_candidates(rows) == expected
    assert internship_feed._board_candidates(rows[::-1]) == expected


def test_newer_or_tied_closure_wins_over_an_open_duplicate():
    rows = [
        listing(GREENHOUSE, active=False, date_updated=200),
        listing(GREENHOUSE, date_updated=100),
        listing(LEVER, active=False),
        listing(LEVER + "/apply"),
        listing(ASHBY, date_updated=300),
        listing(ASHBY, is_visible=False, date_updated=200),
    ]
    result = internship_feed._board_candidates(rows)
    assert [entry["provider"] for entry in result] == ["ashby"]
    assert internship_feed._board_candidates(rows[::-1]) == result


@pytest.mark.parametrize("title", [
    "Data Engineering Co-op", "Analytics Engineer Intern", "Data-Platform Intern",
    "Data Infra Engineer Intern", "Intern, Data Warehouse", "BI Engineer Internship",
    "Data Analyst Intern", "Business Intelligence Intern", "Intern - Data Analytics",
])
def test_data_rotation_hint_requires_an_explicit_internship_title(title):
    [candidate] = internship_feed._board_candidates([
        listing(title=title), listing(GREENHOUSE + "2", title="Designer Intern", date_posted=200),
    ])
    assert candidate["data_internship"] and candidate["count"] == 2
    assert "title" not in candidate


@pytest.mark.parametrize("title", [
    None, [], "Data Center Intern", "Trading Analyst Intern", "Data Engineer",
    "Machine Learning Intern", "Database Engineer Intern", "Data Analyst Intern " + "x" * 400,
])
def test_unrelated_or_bad_titles_keep_board_in_general_pool(title):
    [candidate] = internship_feed._board_candidates([listing(category="AI/ML/Data", title=title)])
    assert not candidate["data_internship"]


def test_closed_hidden_and_revised_postings_cannot_reserve_a_rotation_slot():
    rows = [
        listing(title="Data Analyst Intern"),
        listing(active=False),
        listing(GREENHOUSE + "2", title="Data Analyst Intern", is_visible=False),
        listing(GREENHOUSE + "3", title="Data Analyst Intern"),
        listing(GREENHOUSE + "3", title="Design Intern", date_updated=101),
    ]
    [candidate] = internship_feed._board_candidates(rows)
    assert candidate["count"] == 1 and not candidate["data_internship"]
    assert internship_feed._board_candidates(rows[::-1]) == [candidate]


def test_inactive_hidden_malformed_and_nonposting_links_are_ignored():
    invalid = [
        None, 1, " ", "https://[malformed", LEVER.replace("https:", "http:"),
        "https://boards.greenhouse.io/embed/job_app?for=acme&token=12345",
        "https://boards.greenhouse.io/api/jobs/12345",
        "https://boards.greenhouse.io/../jobs/12345",
        "https://boards.greenhouse.io/com1/jobs/12345",
        "https://boards.greenhouse.io/%2e%2e/jobs/12345",
        "https://boards.greenhouse.io/foo%2fbar/jobs/12345",
        "https://boards.greenhouse.io/user/jobs/abc",
        "https://boards.greenhouse.io.evil.example/company/jobs/12345",
        "https://evil.example@boards.greenhouse.io/company/jobs/12345",
        "https://boards.greenhouse.io:123/company/jobs/12345",
        "https://jobs.ashbyhq.com/acme", "https://jobs.lever.co/acme/apply",
        ASHBY + "/wrong", LEVER + "/application",
    ]
    rows = [listing(url) for url in invalid]
    rows.extend([
        None, {}, listing(active="true"), listing(is_visible=1), listing(company_name="  "),
        listing(company_name=None), listing(active=False), listing(is_visible=False),
    ])
    assert internship_feed._board_candidates(rows) == []


def mock_stream(monkeypatch, payload, status=200):
    @contextmanager
    def stream(method, url, *, headers, timeout, follow_redirects):
        assert method == "GET"
        assert url == internship_feed.FEED_URL
        assert not follow_redirects
        assert timeout == 3
        assert headers["Accept"] == "application/vnd.github.raw+json"
        yield httpx.Response(status, request=httpx.Request(method, url), json=payload)

    monkeypatch.setattr(httpx, "stream", stream)


def test_reads_directory_without_following_links_or_exposing_private_fields(monkeypatch):
    mock_stream(monkeypatch, [listing(description="ignored", email="ignored", title="Data Engineer Intern")])
    assert internship_feed.discover_boards(timeout=3) == [
        {"provider": "greenhouse", "board": "example_co", "company_name": "Example Corp",
         "count": 1, "data_internship": True}
    ]


def test_propagates_errors_for_policy_to_fall_back_to_curated_boards(monkeypatch):
    mock_stream(monkeypatch, [], status=429)
    with pytest.raises(httpx.HTTPStatusError):
        internship_feed.discover_boards(timeout=3)
    mock_stream(monkeypatch, {})
    with pytest.raises(ValueError, match="array"):
        internship_feed.discover_boards(timeout=3)
    monkeypatch.setattr(internship_feed, "MAX_FEED_BYTES", 40)
    mock_stream(monkeypatch, [listing()])
    with pytest.raises(ValueError, match="download limit"):
        internship_feed.discover_boards(timeout=3)
