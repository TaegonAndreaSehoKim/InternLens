import pytest

from src.ranking.location import location_status


@pytest.mark.parametrize(("preferred", "location"), [
    ("California", "San Francisco, CA"),
    ("CA", "San Mateo, California, United States"),
    ("California", "San Francisco"),
    ("CA", "San Francisco, United States"),
    ("California", "Ontario, CA, USA"),
    ("California", "Austin | San Francisco Office"),
    ("California", "Mountain View, CA, USA"),
    ("Texas", "6105 Tennyson Pkwy, Suite 300, Plano TX 75024"),
    ("Georgia", "Atlanta"),
    ("WA", "Seattle"),
    ("Washington DC", "Washington, D.C."),
    ("Massachusetts", "Cambridge, MA"),
    ("New York City", "New York, NY (HQ)"),
    ("NY", "NYC"),
    ("oregon", "Portland, OR"),
    ("indiana", "Indianapolis, IN 46202"),
    ("US", "Seattle, WA, U.S."),
    ("United States", "Remote - USA"),
    ("UK", "London, England, United Kingdom"),
    ("Canada", "Toronto, Ontario, Canada"),
    ("Montreal", "Toronto, Ontario, Canada | Montreal, Quebec, Canada"),
    ("서울", "서울, 대한민국"),
])
def test_explicit_geographic_evidence_and_scoped_city_aliases(preferred, location):
    assert location_status({"preferred_locations": [preferred.lower()]}, {"location": location}) == "matched"


@pytest.mark.parametrize(("preferred", "location"), [
    ("US", "Austin, TX"),
    ("US", "Austin"),
    ("CA", "Toronto, Ontario, Canada"),
    ("California", "Vancouver, BC, CA"),
    ("California", "San Jose, Costa Rica"),
    ("California", "San Francisco, Argentina"),
    ("Canada", "Los Angeles, CA"),
    ("Canada", "CA"),
    ("Indiana", "Based in Chicago"),
    ("Indiana", "Remote in US"),
    ("New York City", "Buffalo, NY"),
    ("Oregon", "London OR Brussels"),
    ("Oregon", "Portland, ME"),
    ("Washington", "Washington, DC"),
    ("Mexico", "New Mexico"),
    ("Virginia", "Charleston, West Virginia"),
    ("Massachusetts", "Cambridge, United Kingdom"),
    ("Georgia", "Atlanta, Texas"),
    ("York", "Yorkshire"),
])
def test_no_country_inference_substring_matches_or_unqualified_state_guess(preferred, location):
    assert location_status({"preferred_locations": [preferred]}, {"location": location}) == "mismatch"


@pytest.mark.parametrize(("preferences", "location", "mode", "expected"), [
    ([], "", "", "open"),
    ([" ", None], "Remote", "hybrid", "open"),
    (["Remote"], "Austin, TX", "hybrid", "mismatch"),
    (["Hybrid"], "Remote", "hybrid", "matched"),
    (["Remote"], "Austin, TX", "", "unknown"),
    (["Remote"], "Fully remote", "", "matched"),
    (["On-site"], "Austin", "in office", "matched"),
    (["Seattle", "Remote"], "Seattle, WA", "onsite", "matched"),
    (["Seattle", "Remote"], "New York", "remote", "matched"),
    (["New York"], "", "remote", "unknown"),
    (["California"], "Remote", "", "unknown"),
    (["Seattle"], "N/A", "", "unknown"),
    (["Texas"], None, "", "unknown"),
])
def test_open_unknown_and_work_modes(preferences, location, mode, expected):
    assert location_status({"preferred_locations": preferences}, {"location": location, "remote_status": mode}) == expected
