"""Interpret declared work modes and geography separately from eligibility."""

from __future__ import annotations

import re


_STATES = {
    "al": "alabama", "ak": "alaska", "az": "arizona", "ar": "arkansas", "ca": "california",
    "co": "colorado", "ct": "connecticut", "de": "delaware", "fl": "florida", "ga": "georgia",
    "hi": "hawaii", "id": "idaho", "il": "illinois", "in": "indiana", "ia": "iowa",
    "ks": "kansas", "ky": "kentucky", "la": "louisiana", "me": "maine", "md": "maryland",
    "ma": "massachusetts", "mi": "michigan", "mn": "minnesota", "ms": "mississippi",
    "mo": "missouri", "mt": "montana", "ne": "nebraska", "nv": "nevada",
    "nh": "new hampshire", "nj": "new jersey", "nm": "new mexico", "ny": "new york",
    "nc": "north carolina", "nd": "north dakota", "oh": "ohio", "ok": "oklahoma",
    "or": "oregon", "pa": "pennsylvania", "ri": "rhode island", "sc": "south carolina",
    "sd": "south dakota", "tn": "tennessee", "tx": "texas", "ut": "utah", "vt": "vermont",
    "va": "virginia", "wa": "washington", "wv": "west virginia", "wi": "wisconsin",
    "wy": "wyoming", "dc": "washington dc",
}
# Only infer a state when a posting supplies an unqualified, recognizable
# city. Cambridge, Portland and Arlington need an explicit state.
_CITY_STATES = {
    city: code
    for code, cities in {
        "ca": ("san francisco", "san francisco bay area", "san jose", "palo alto", "mountain view",
               "san mateo", "los angeles", "san diego", "santa clara", "sunnyvale", "irvine"),
        "ny": ("new york city", "new york", "nyc"),
        "tx": ("austin", "dallas", "houston", "san antonio"),
        "ga": ("atlanta",), "ma": ("boston",), "il": ("chicago",), "wa": ("seattle",),
        "co": ("denver", "boulder"), "pa": ("pittsburgh", "philadelphia"),
        "nc": ("charlotte", "raleigh"), "fl": ("miami", "orlando"), "tn": ("nashville",),
        "az": ("phoenix",), "mn": ("minneapolis",), "mi": ("detroit",),
        "ut": ("salt lake city",), "nv": ("las vegas",),
    }.items()
    for city in cities
}
_MODES = {
    "on site": "onsite", "onsite": "onsite", "in office": "onsite", "office": "onsite",
    "remote": "remote", "fully remote": "remote", "remote only": "remote", "hybrid": "hybrid",
}
_MODE_PATTERN = re.compile(r"\b(?:fully remote|remote only|remote|hybrid|on site|onsite|in office)\b")
_MISSING = {"", "n a", "na", "unknown", "unspecified", "not specified", "multiple locations", "tbd"}
_COUNTRY_ALIASES = {"us": "united states", "usa": "united states", "uk": "united kingdom"}
_US = re.compile(r"\b(?:usa?|united states(?: of america)?)\b")
_CANADA = re.compile(r"\b(?:canada|ontario|quebec|toronto|montreal|ottawa|vancouver bc)\b")


def _words(value: str) -> str:
    return " ".join(re.findall(r"\w+", (value or "").casefold().replace(".", "")))


def _geography(location: str) -> set[str]:
    """Match postal codes in address positions only, never in running text."""
    terms = set()
    if _words(location) in _MISSING:
        return terms
    for site in re.split(r"[|;/]", location):
        # Avoid interpreting country code CA in a Canadian address as California.
        site = re.sub(r"\bwashington,?\s+d\.?c\.?\b", "District of Columbia", site, flags=re.I)
        site = re.sub(r"\b(?:hq|(?:in[ -])?office)\b|\b\d{5}(?:-\d{4})?\b", "", site, flags=re.I)
        key = " ".join(_MODE_PATTERN.sub("", _words(site)).split())
        if key in _MISSING:
            continue
        canada = _CANADA.search(key) and not _US.search(key)
        city = _US.sub("", key).strip()
        if city in _CITY_STATES:
            terms.add(_STATES[_CITY_STATES[city]])
        for part in site.split(","):
            place = " ".join(_MODE_PATTERN.sub("", _words(part)).split())
            place = re.sub(r"\b(?:usa|us|uk)\b$", lambda m: _COUNTRY_ALIASES[m[0]], place)
            if place in _MISSING:
                continue
            if place == "new york":
                terms.add("new york city")
            if place == "district of columbia":
                terms.add("washington dc")
                terms.add(place)
                continue
            # Match a standalone postal code, or a trailing code in "Plano TX".
            # In "London OR Brussels" neither the connector nor the cities
            # supply a US state.
            address = re.sub(r"\s+united states(?: of america)?$", "", place)
            code = address.split()[-1]
            if code == "ca" and canada:
                terms.add("canada")
                continue
            if code in _STATES and (place == code or re.search(rf"\b{code.upper()}\b", part)):
                terms.add(_STATES[code])
            terms.add(place)
    return terms


def _matches(preference: str, places: set[str]) -> bool:
    target = _STATES.get(preference) or _COUNTRY_ALIASES.get(preference, preference)
    if target in {"new york city", "nyc"}:
        return bool({"new york city", "nyc"} & places)
    if target in _STATES.values() or target == "mexico":
        # State and country names can be part of different geographic names,
        # e.g. West Virginia, Washington DC or New Mexico.
        return any(place == target or place == target + " united states" for place in places)
    return any(f" {target} " in f" {place} " for place in places)


def location_status(profile: dict, job: dict) -> str:
    """Accept any requested place or mode, keeping missing evidence distinct."""
    preferences = {_words(value) for value in profile.get("preferred_locations") or []} - _MISSING
    if not preferences:
        return "open"
    location = job.get("location") or ""
    mode = _MODES.get(_words(job.get("remote_status")))
    modes = {mode} if mode else {_MODES[m] for m in _MODE_PATTERN.findall(_words(location))}
    wanted_modes = {_MODES[p] for p in preferences if p in _MODES}
    if modes & wanted_modes:
        return "matched"
    wanted_places = preferences - _MODES.keys()
    places = _geography(location) if wanted_places else set()
    if any(_matches(target, places) for target in wanted_places):
        return "matched"
    if (wanted_modes and not modes) or (wanted_places and not places):
        return "unknown"
    return "mismatch"
