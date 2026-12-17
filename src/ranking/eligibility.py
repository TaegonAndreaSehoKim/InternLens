"""Check explicit posting constraints separately from skill fit.

An unresolved requirement prompts verification. Only a clear contradiction with
a known profile field (or a passed application deadline) blocks the application.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from src.preprocessing.job_requirements import sponsorship_is_unavailable


SPONSORSHIP_UNKNOWN = "Confirm visa sponsorship availability"
_UNSET = object()
_DEADLINE = re.compile(
    r"\b(?:application deadline|applications (?:will )?close|apply by|"
    r"(?:job )?posting (?:is scheduled to|will) close|job post (?:is scheduled to|will) close)"
    r"\s*(?:(?:is|on|extended to)\s*|[:–-]\s*)?"
    r"(\d{4}-\d{2}-\d{2}|[a-z]{3,9} \d{1,2}(?:st|nd|rd|th)?,? \d{4})\b", re.I,
)


def _utc(dt: datetime) -> datetime:
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _cutoff(value: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if len(value) != 10:
            return _utc(dt)
    except ValueError:
        value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", value, flags=re.I)
        for fmt in ("%B %d %Y", "%b %d %Y"):
            try:
                dt = datetime.strptime(value.replace(",", ""), fmt)
                break
            except ValueError:
                continue
        else:
            return None
    # Date-only deadlines include the entire stated day.
    if dt.date() == datetime.max.date():
        return None
    return _utc(dt) + timedelta(days=1)


def application_deadline(job: dict) -> datetime | None:
    """Prefer the structured deadline. The snapshot TTL is not an application deadline."""
    for key in ("application_deadline", "valid_through"):
        if job.get(key) and (dt := _cutoff(str(job[key]).strip())):
            return dt
    description = (job.get("description") or "").lower()
    if not any(term in description for term in ("deadline", "apply by", "will close", "applications close", "scheduled to close")):
        return None
    matches = _DEADLINE.findall(description)
    # A later date in the posting can extend a previous deadline.
    return max((dt for value in matches if (dt := _cutoff(value))), default=None)


_MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
_SEASONS = {
    "spring": (1, 6), "summer": (5, 9), "fall": (8, 12), "autumn": (8, 12),
    "spring/summer": (1, 9), "winter": (1, 12),
}
_DATE = (
    r"(?:(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|"
    r"fall|autumn|winter|spring|summer|spring/summer)\.?,?\s+)?20\d{2}(?:-(?:0[1-9]|1[0-2])\b)?\b"
)
# Only bind years adjacent to a graduation expression. Posting dates, program
# terms and application deadlines elsewhere in the same sentence are unrelated.
_GRADUATION = re.compile(
    r"\b(?:graduat(?:e|ed|ion|ing)(?: dates?)?|class of)\b\s*(?::|-)?\s*"
    r"(?:(?:in|is|of|expected|on(?! or)|from)\s+)?"
    r"(?:(?P<op>between|before|after|by|no later than|no earlier than|on or before|on or after)\s+)?"
    rf"(?P<first>{_DATE})"
    rf"(?:\s*(?:\(rising \w+\)\s*)?(?P<sep>or|and|to|through|[-–—&/])\s*(?P<last>{_DATE})"
    r"|\s+or (?P<limit>later|earlier))?"
)


def _month_range(value: str) -> tuple[int, int]:
    """Map a numeric month, season or whole year to inclusive month indices."""
    year = re.search(r"20\d{2}", value)
    base = int(year[0]) * 12
    if len(value) == year.end() + 3:
        month = int(value[-2:])
        return base + month, base + month
    if value[:3] in _MONTHS:
        month = _MONTHS.index(value[:3]) + 1
        return base + month, base + month
    season = value[:year.start()].strip()
    # Winter can fall at either end of the year. Avoid rejecting either one.
    lo, hi = _SEASONS.get(season, (1, 12))
    return base + lo, base + hi


def _allowed_months(match: re.Match) -> list[tuple[int, int]]:
    start, end = _month_range(match["first"])
    if match["last"]:
        second = _month_range(match["last"])
        if match["sep"] == "or" and not match["op"]:
            return [(start, end), second]
        end = second[1]
    if match["op"] == "before":
        return [(0, start - 1)]
    if match["op"] == "after":
        return [(end + 1, 99999)]
    if match["limit"] == "later" or match["op"] in {"no earlier than", "on or after"}:
        return [(start, 99999)]
    if match["limit"] == "earlier" or match["op"] in {"by", "no later than", "on or before"}:
        return [(0, end)]
    return [(start, end)]


def _check_graduation(grad_date: str, text: str, blockers: list[str], review: list[str]) -> None:
    matches = [match for line in text.splitlines() for match in _GRADUATION.finditer(line)]
    if not matches:
        return
    windows = [window for m in matches for window in _allowed_months(m)]
    evidence = " or ".join(dict.fromkeys(m[0] for m in matches))
    candidate = re.search(_DATE, grad_date.lower())
    if candidate:
        first, last = _month_range(candidate[0])
        if any(lo <= first <= last <= hi for lo, hi in windows):
            return
        # Academic terms overlap and schools vary in their start dates.
        for m in matches:
            if m["op"] in {"before", "after"} and m["first"].split()[0] in _SEASONS:
                lo, hi = _month_range(m["first"])
                if first <= hi and last >= lo:
                    review.append(f"Verify the exact term boundary ({evidence})")
                    return
        if not any(first <= hi and last >= lo for lo, hi in windows):
            blockers.append(f"Graduation timing may not match this role ({evidence})")
            return
    review.append(f"Check your graduation date against the posting ({evidence})")


_OPTIONAL = re.compile(
    r"\b(?:preferred|optional|desirable|a (?:plus|bonus)|nice to have|not (?:required|necessary)|"
    r"ideally|preferably|a (?:strong )?asset|no (?:minimum )?(?:gpa|experience|degree) required)\b"
)
_RELEVANT = (
    "graduat", "class of", "enroll", "pursu", "return", "semester", "academic term",
    "bachelor", "master", "degree", "undergraduate", "experience", "gpa", "citizen", "person",
    "authoriz", "authoris", "eligible to work", "clearance", "onsite", "on-site", "on site", "week", "month",
    "internship", "co-op", "office", "quarter", "right to work", "visa", "permit", "reside", "live in",
    "must be based", "must be located", "relocate", "mba", "green card", "available for",
    "availability for", "commit to", "start date", "start term", "work period", "for a year",
    "for one year", "for a full year", "for 1 year", "placement",
)


def _clauses(value: str, *, v4: bool = False):
    text = (value or "").lower().replace("’", "'").replace("u.s.", "us").replace("ph.d.", "phd")
    text = text.replace("m.s.", "ms").replace("b.s.", "bs").replace("m.b.a.", "mba")
    text = text.replace("b.a.", "ba").replace("m.a.", "ma")
    if v4:
        text = text.replace("j.d.", "jd").replace("juris doctorate", "juris doctor")
    for line in re.split(r"[\n;!?]|\.(?=\s|$)", text):
        academic = v4 and (re.search(r"\b(?:jd|juris doctor|law school)\b", line) or _CLASS_YEAR.search(line))
        if academic or any(word in line for word in _RELEVANT) or re.search(r"\b(?:ms|bs)\b", line):
            yield " ".join(line.lstrip("-•* ").split())


@lru_cache(maxsize=1536)
def _requirements(title: str, minimum: str, preferred: str, description: str, v4: bool) -> tuple[str, frozenset[str]]:
    # Only public posting text is cached. Applicant checks run on every call.
    # A preferred bullet can also occur in the full description.
    ignored = set(_clauses(preferred, v4=v4))
    lines, minimums = {}, set()
    for field, body in (("title", title), ("min_qualifications", minimum), ("description", description)):
        for clause in _clauses(body, v4=v4):
            if field == "description" and clause in ignored:
                continue
            # An optional domain qualifier can follow a required internship.
            clause = re.sub(r"\s*\([^()]*\bpreferred\b[^()]*\)", "", clause)
            if clause and not _OPTIONAL.search(clause):
                lines[clause] = None
                if field == "min_qualifications":
                    minimums.add(clause)
    return "\n".join(lines), frozenset(minimums)


_DEGREE = re.compile(
    r"\b(?:pursuing|pursuit of|working towards?|enrolled in|must (?:hold|have)|requires?|minimum of) (?:an? |the )?"
    r"(?:full[- ]time )?(?P<degree>master|bachelor|ms|bs)(?:'?s)?\b"
    r"|\b(?P<required>master|bachelor|ms|bs)(?:'?s)? (?:degree )?(?:is )?(?:required|only)\b"
    r"|\b(?P<joint>ms|master)(?:'?s)?\s*(?:or|/)\s*phd\b"
    r"|\bphd\s*(?:or|/)\s*(?P<reverse>ms|master)(?:'?s)?\b"
)
_CLASS_YEAR = re.compile(
    r"\b(?:first|second|third|fourth|1st|2nd|3rd|4th)[ -]year (?:law |university |college )?students?\b"
    r"|\b(?:have completed|must complete|completion of|enrolled in) (?:at least )?(?:the |your )?"
    r"(?:first|second|third|fourth|1st|2nd|3rd|4th)[ -]year (?:of|in)\b"
)
_LAW = re.compile(
    r"\b(?:enrolled in|pursuing|working towards?|must have|requires?) (?:an? |the )?"
    r"(?:accredited )?(?:jd|juris doctor|law school)\b"
    r"|\blaw students? \((?:jd|juris doctor)\)"
    r"|\b(?:jd|juris doctor|law school)(?: (?:students?|candidates?|degree|enrollment))?(?: is)?[- ](?:only|required)\b"
)
_MBA = re.compile(
    r"\b(?:enrolled in|pursuing|working towards?|must have|requires?) (?:an? |the )?(?:full[- ]time )?mba\b"
    r"|\bmba(?: (?:students?|candidates?|degree))?(?: is)?[- ](?:only|required)\b"
)
_ALTERNATIVE = re.compile(r"\b(?:equivalent|associate|bootcamp|high school|recent graduate or)\b")
_UNDERGRAD_ONLY = re.compile(r"\b(?:undergraduates?|undergraduate students?|bachelor'?s students?) only\b")
_EDUCATION_LEVELS = {"associate": 1, "bachelor": 2, "master": 3, "phd": 4}
_EXPERIENCE = re.compile(
    r"\b(\d{1,2})(?:\+|[-–]\d{1,2})?\s+(years?|months?) (?:of )?(?:\w+ ){0,3}experience\b"
)
_GPA = re.compile(r"\bgpa(?: of|:| is| must be)?(?: at least)?\s*(\d(?:\.\d+)?)|(\d(?:\.\d+)?)\+? (?:cumulative )?gpa\b")
_RETURN = re.compile(
    r"\breturn(?:ing)? (?:back )?to (?:(?:an?|the|your) )?(?:school|college|university|degree[- ]program|studies)\b"
    r"|\breturn(?:ing)? to the program (?:after|following)\b"
    r"|\b(?:one|1) (?:academic )?(?:term|semester|quarter)(?:/(?:quarter|semester))? (?:left|remaining|after)\b"
)
_PREVIOUS_INTERNSHIP = re.compile(
    r"\b(?:previous|prior)(?! to\b)(?: [\w/-]+){0,5} internships?\b"
    r"|\b(?:completed|have) (?:at least )?(?:one|1|an) internship\b"
)
_INTERNSHIP_ALTERNATIVES = re.compile(
    r"\b(?:coursework|projects?|co[- ]?op|research|clubs?|equivalent|other experience)\b.*\bor\b"
    r"|\binternships?(?: experience)? (?:or|and/or)\b|\bno (?:previous|prior) internship"
    r"|\binternships?, .*\bor\b"
)
_AUTHORIZATION = re.compile(
    r"\b(?:authori[sz](?:ed|ation) to work|work authori[sz]ation|eligible to work|right to work)\b"
)
_SPECIAL_STATUS = re.compile(
    r"\b(?:must|requires?|only|obtain|eligible for|ability to get)\b.{0,75}"
    r"\b(?:citizens?|citizenship|us persons?|security clearance|green card)\b"
    r"|\b(?:citizenship|security clearance|us persons?(?: status)?|green card) (?:is )?required\b"
    r"|\b(?:us|united states) (?:citizenship|citizens?|persons? status)\b"
)
_VISA = re.compile(
    r"\b(?:residency and employment|employment|residency) .{0,45}requires? .{0,35}\b(?:visa|permits?)\b"
    r"|\b(?:visa or work permit|work permit|visa application|visa processing|visa issuance)\b"
)
_RESIDENCE = re.compile(
    r"\b(?:must|required to|need to) (?:currently )?(?:live in|reside in|be based in|be located in|relocate to)\b"
)
_ONSITE = re.compile(
    r"\b(?:work(?:ing)?|internship|must|available|ability to complete|requires?|full[- ]time|days? per week|hybrid)\b"
    r".{0,60}?\b(?<!communicate )(?:on[ -]?site|in[ -]person|in[ -]office)\b"
    r"(?! (?:interview|events?|gym|perks?|meals?|caf[eé]))"
    r"|\b(?:on[ -]?site|in[ -]person) (?:internship|attendance|presence|role|position|team|work)\b"
    r"|\b(?:work(?:ing)? (?:out of|in|from)|be based (?:in|at)) (?:our|the) (?:[\w,-]+ ){0,5}offices?\b"
)
_SPONSORS = re.compile(
    r"\bsponsorship (?:is |will be )?(?:available|offered|provided|supported)\b"
    r"|\b(?:will|can|able to) sponsor\b|\bwe (?:offer|provide|support) (?:visa )?sponsorship\b", re.I,
)
_SEASON = r"(?:spring|summer|fall|autumn|winter)"
_TERM = re.compile(
    rf"\b(?:(20\d\d) )?({_SEASON}(?:\s*(?:[/,&-]|or|and)\s*{_SEASON})*)(?: (?:of )?(20\d\d))?\b"
)
_PERIOD = re.compile(
    r"\b(?:available for|availability for|commit to|internship[s]? (?:begins?|runs?|starts?|for|during|in)|"
    r"co-op (?:begins?|runs?|starts?|for|during|in)|start (?:date|term)|work period)\b"
)
_NUMBER = {word: i for i, word in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
_DURATION = re.compile(
    r"\b(?P<minimum>\d{1,2}|" + "|".join(_NUMBER) + r")"
    r"(?:\s*(?:[-–—]|to|or)\s*\d{1,2}| or more|\+)?[ -](?:consecutive )?"
    r"(?P<unit>week|month)s?\b(?! (?:of )?(?:experience|paid leave))"
)
_DURATION_CONTEXT = re.compile(
    r"\b(?:interns?|internships?|co[- ]?ops?|placements?|fellowships?|available|availability|commit(?:ment)?|duration|"
    r"program (?:runs|lasts)|ability to complete|able to work|work full[- ]time)\b"
)
_YEAR_PLACEMENT = re.compile(
    r"\b(?:year[- ]long|(?:one|1)[- ]year) (?:internship|co[- ]?op|placement|fellowship)\b"
    r"|\b(?:join us for|commit to|(?:internship|co[- ]?op|placement|fellowship) (?:lasts|runs for)) "
    r"(?:a|one|1) (?:full )?year\b(?![- ](?:end|of experience))"
)
_DAY = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?(?:,? 20\d\d)?"
_CALENDAR_RANGE = re.compile(rf"\b{_DAY}\s*(?:[-–—]|to|through)\s*{_DAY}\b")


def _terms(value: str) -> set[tuple[str, str]]:
    terms = set()
    for year_before, names, year_after in _TERM.findall(value.lower().replace("autumn", "fall")):
        if year := year_after or year_before:
            terms.update((season, year) for season in re.findall(_SEASON, names))
    return terms


def _check_schedule(profile: dict, title: str, text: str, blockers: list[str], review: list[str]) -> None:
    target = _terms(profile.get("target_term") or "")
    terms = _terms(title) if target else set()
    weeks = profile.get("available_weeks")
    lengths = set()
    for line in text.splitlines():
        if target and not re.search(r"graduat|class of|apply by|return to|returning to", line):
            if _PERIOD.search(line) or re.search(rf"{_SEASON} 20\d\d (?:internship|co-op)", line):
                terms.update(_terms(line))
        if re.search(r"\b(?:leave|vacation|benefits?|up to|within the last)\b", line):
            continue
        if _YEAR_PLACEMENT.search(line):
            lengths.add((52, 52, "one year", False))
        if not _DURATION_CONTEXT.search(line):
            continue
        if _CALENDAR_RANGE.search(line) and not _GRADUATION.search(line):
            review.append("Confirm availability for the posted internship dates")
        for duration in _DURATION.finditer(line):
            if re.search(r"\bwithin (?:the )?$", line[:duration.start()]):
                continue
            label = duration["minimum"]
            count = int(label) if label.isdigit() else _NUMBER[label]
            if not count:
                continue
            # A calendar month spans 28–31 days. Only reject when even the shortest
            # possible minimum cannot fit. Preserve uncertainty near the boundary.
            is_month = duration["unit"] == "month"
            low = 4 * count if is_month else count
            high = (31 * count + 6) // 7 if is_month else count
            if is_month and count == 12:
                low = high = 52
            flexible = bool(re.search(r"\b(?:approximately|typically|about|around|flexible)\b", line))
            lengths.add((low, high, f"{count} {duration['unit']}" + ("s" if count > 1 else ""), flexible))
    if profile.get("ranking_version") == "v4":
        requested = (profile.get("target_term") or "").lower().replace("autumn", "fall")
        wanted = set(re.findall(rf"\b{_SEASON}\b", requested))
        offered = set(re.findall(rf"\b{_SEASON}\b", title.lower().replace("autumn", "fall")))
        offered.update(name for name, _ in terms)
        # A season in a title may be explicit even when the year is absent.
        # Honor alternatives such as Spring/Summer before reporting a conflict.
        conflict = bool(wanted and offered and wanted.isdisjoint(offered))
        if target and terms and not terms.intersection(target):
            undated = offered - {season for season, _ in terms}
            conflict = not bool(wanted & undated)
        if conflict:
            period = " or ".join(f"{s.title()} {y}" for s, y in sorted(terms))
            period = period or " or ".join(s.title() for s in sorted(offered))
            messages = blockers if profile.get("strict_term") else review
            messages.append(f"Internship term differs from the requested term ({period})")
    elif target and terms and not terms.intersection(target):
        period = " or ".join(f"{season.title()} {year}" for season, year in sorted(terms))
        blockers.append(f"Internship term differs from the requested term ({period})")
    if lengths:
        # A program may offer several term lengths or give one length in two units.
        low, high, label, flexible = min(lengths)
        if weeks is not None and weeks < low and not flexible:
            blockers.append(f"Available weeks fall below the internship duration ({label})")
        elif weeks is None or weeks < high:
            review.append(f"Check availability for {label}")


_COUNTRY_ALIASES = {
    "united states of america": "us", "united states": "us", "usa": "us", "us": "us",
    "united kingdom": "uk", "gb": "uk", "uk": "uk", "canada": "ca", "france": "fr",
    "germany": "de", "qatar": "qa", "italy": "it", "ireland": "ie", "australia": "au",
    "singapore": "sg", "india": "in", "netherlands": "nl", "switzerland": "ch",
}
_COUNTRY = re.compile(r"\b(?:" + "|".join(_COUNTRY_ALIASES) + r")\b")


def _check_work_conditions(profile: dict, text: str, review: list[str]) -> None:
    authorized = set()
    for country in profile.get("authorized_countries") or []:
        key = country.strip().lower().replace(".", "")
        authorized.add(_COUNTRY_ALIASES.get(key, key))
    for clause in text.splitlines():
        if re.search(r"\b(?:discrimination|discriminate|without regard|regardless of)\b", clause):
            continue
        if _SPECIAL_STATUS.search(clause):
            review.append("Check citizenship, clearance or restricted work authorization requirements")
        elif _AUTHORIZATION.search(clause):
            locations = {_COUNTRY_ALIASES[place] for place in _COUNTRY.findall(clause)}
            if not locations or not locations.issubset(authorized):
                review.append("Confirm work authorization for the posting's location")
        if _VISA.search(clause):
            review.append("Check the posting's visa and local employment permit requirements")
        if _RESIDENCE.search(clause):
            review.append("Confirm the required residence or relocation for this position")
    if _ONSITE.search(text):
        review.append("Confirm your availability for on-site work")


def _check_qualifications(profile: dict, text: str, minimums: frozenset[str], blockers: list[str], review: list[str]) -> None:
    degree = str(profile.get("degree_level") or "").lower().replace(".", "")
    degree = {"ms": "master", "msc": "master", "ma": "master", "ba": "bachelor",
              "bs": "bachelor", "bsc": "bachelor"}.get(degree, degree)
    is_mba = "mba" in degree or "master of business administration" in degree
    level = 3 if is_mba else next((n for name, n in _EDUCATION_LEVELS.items() if name in degree), None)
    years = profile.get("years_of_experience")
    if not isinstance(years, (int, float)) or years < 0:
        years = None
    if profile.get("ranking_version") == "v4" and _CLASS_YEAR.search(text):
        review.append("Confirm the required year of study")
    if _UNDERGRAD_ONLY.search(text):
        if level and level > _EDUCATION_LEVELS["bachelor"]:
            blockers.append("This role is limited to undergraduate students")
        elif not level:
            review.append("Confirm undergraduate enrollment")
    for clause in text.splitlines():
        if (profile.get("ranking_version") == "v4" and _LAW.search(clause)
                and degree not in {"jd", "juris doctor"} and not _ALTERNATIVE.search(clause)):
            if re.search(r"\b(?:master'?s?|bachelor'?s?|ms|bs|phd|llm|llb|mba)\b", clause):
                review.append("Confirm the accepted law degree alternatives")
            elif not level:
                review.append("Confirm the JD or law school requirement")
            else:
                blockers.append("This role requires a JD or law school enrollment")
        match = _DEGREE.search(clause)
        if _MBA.search(clause) and not is_mba and not _ALTERNATIVE.search(clause):
            if not re.search(r"\b(?:master'?s?|bachelor'?s?|ms|bs|phd)\b", clause):
                if not level or degree in {"master's", "masters"}:
                    review.append("Confirm enrollment in the required MBA program")
                else:
                    blockers.append("This role requires enrollment in an MBA program")
        if match and not _ALTERNATIVE.search(clause):
            target = match["degree"] or match["required"] or match["joint"] or match["reverse"]
            target = {"ms": "master", "bs": "bachelor"}.get(target, target)
            if target == "master" and re.search(r"bachelor|\b(?:bs|ba)\b|undergraduate", clause):
                target = "bachelor"
            if level is None:
                review.append(f"Confirm the {target}'s degree requirement")
            elif level < _EDUCATION_LEVELS[target]:
                blockers.append(f"This role requires at least a {target}'s degree or enrollment")
        if (match := _EXPERIENCE.search(clause)) and int(match[1]) > 0:
            # Zero is also the default when experience was never entered.
            amount = int(match[1]) / (12 if match[2].startswith("month") else 1)
            if not years or years < amount:
                if years and re.search(r"\b(?:at least|minimum|must|required)\b", clause):
                    blockers.append(f"Experience below the stated minimum ({match[0]})")
                else:
                    review.append(f"Confirm the experience requirement ({match[0]})")
            elif re.search(r"\b(?:relevant|related|specialized|technical)\b|"
                           r"\bexperience (?:working )?(?:with|in|using|building|developing)\b", clause):
                # The profile records overall employment duration. It does
                # not establish how many years were spent in a specific field.
                review.append(f"Confirm relevant experience for this field ({match[0]})")
        if _PREVIOUS_INTERNSHIP.search(clause) and not _INTERNSHIP_ALTERNATIVES.search(clause):
            if clause in minimums or re.search(r"\b(?:must|required|requires|at least)\b", clause):
                if profile.get("prior_internship") is False:
                    blockers.append("This role requires previous internship experience")
                elif profile.get("prior_internship") is None:
                    review.append("Confirm previous internship experience")
    if gpa := _GPA.search(text):
        review.append(f"Confirm the GPA requirement ({gpa[1] or gpa[2]})")
    if _RETURN.search(text):
        review.append("Confirm you can return to school after the internship")
    elif re.search(r"\b(?:currently enrolled|must be enrolled|enrolled throughout)\b", text):
        review.append("Confirm enrollment for the required academic term")


def assess_eligibility(
    profile: dict,
    job: dict,
    *,
    now: datetime,
    deadline: datetime | None | object = _UNSET,
    sponsorship_unavailable: bool | None = None,
) -> tuple[list[str], list[str]]:
    """Return additional blockers and unresolved checks for the shared ranker."""
    blockers, review = [], []
    text, minimums = _requirements(
        job.get("title") or "", job.get("min_qualifications") or "", job.get("preferred_qualifications") or "",
        job.get("description") or "", profile.get("ranking_version") == "v4",
    )
    _check_graduation(str(profile.get("grad_date") or ""), text, blockers, review)
    _check_qualifications(profile, text, minimums, blockers, review)
    _check_schedule(profile, job.get("title") or "", text, blockers, review)
    _check_work_conditions(profile, text, review)
    unknown = profile.get("ranking_version") == "v4" and profile.get("sponsorship_status", "unknown") == "unknown"
    if sponsorship_unavailable is None and (unknown or profile.get("sponsorship_need")):
        sponsorship_unavailable = sponsorship_is_unavailable(job)
    if unknown and not profile.get("sponsorship_need") and sponsorship_unavailable:
        review.append("Confirm that you can work without employer sponsorship")
    if profile.get("sponsorship_need"):
        policy = "\n".join(job.get(k) or "" for k in ("sponsorship_info", "description", "min_qualifications"))
        if not sponsorship_unavailable and not _SPONSORS.search(policy):
            review.append(SPONSORSHIP_UNKNOWN)
    if deadline is _UNSET:
        deadline = application_deadline(job)
    if isinstance(deadline, datetime) and _utc(now) >= _utc(deadline):
        blockers.append("The application deadline has passed")
    return list(dict.fromkeys(blockers)), list(dict.fromkeys(review))
