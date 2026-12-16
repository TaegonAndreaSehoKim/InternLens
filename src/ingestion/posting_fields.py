"""Common text and field handling for public job boards."""

from __future__ import annotations

import re
from html import unescape
from html.parser import HTMLParser
from typing import Any


def clean_text(value: Any) -> str:
    return "" if value is None else " ".join(str(value).split())


def unique_labels(values: list[Any]) -> list[str]:
    """Keep source order and capitalization, ignoring malformed labels."""
    labels: dict[str, str] = {}
    for value in values:
        if isinstance(value, str) and (label := clean_text(value)):
            labels.setdefault(label.casefold(), label)
    return list(labels.values())


def work_mode(value: str) -> str:
    label = value.casefold().replace("-", "").replace(" ", "")
    if label in {"onsite", "inoffice", "office"}:
        return "onsite"
    if label in {"remote", "fullyremote", "remoteonly"}:
        return "remote"
    if label == "hybrid":
        return "hybrid"
    return ""


_INTERNSHIP_LABEL = re.compile(r"\b(?:intern(?:ship)?|co[- ]?op)\b", re.I)
_INTERNSHIP_DESCRIPTION = re.compile(
    r"\b(?:(?:this|summer)\s+internship|(?:internship|co[- ]?op)\s+program"
    r"|join\s+(?:our\s+)?(?:\d{4}\s+)?intern\s+(?:class|cohort))\b",
    re.I,
)


def has_internship_signal(title: str, employment_type: str, description: str, *, is_html: bool = False) -> bool:
    # Mentoring an intern or requiring a previous internship is weak evidence.
    if _INTERNSHIP_LABEL.search(title) or _INTERNSHIP_LABEL.search(employment_type):
        return True
    if is_html:
        # Only parse plausible candidates. Inline tags can otherwise split
        # strong phrases such as "this <b>internship</b>".
        if not _INTERNSHIP_LABEL.search(description):
            return False
        description = html_text(description)
    return bool(_INTERNSHIP_DESCRIPTION.search(description))


class _PostingText(HTMLParser):
    """Preserve list and paragraph boundaries for requirement extraction."""

    _blocks = {"br", "div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.in_item = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "li":
            self.in_item = True
            self.parts.append("\n- ")
        elif tag in self._blocks:
            self.parts.append(" " if self.in_item else "\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "li":
            self.in_item = False
        if tag in self._blocks:
            self.parts.append(" " if self.in_item else "\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data.replace("\n", " ").replace("\r", " ") if self.in_item else data)


def html_text(value: Any) -> str:
    # Greenhouse often entity-encodes the markup itself, including &amp;nbsp;.
    markup = str(value or "")
    if re.search(r"&lt;/?[a-z]", markup, re.I):
        markup = unescape(markup)
    parser = _PostingText()
    parser.feed(markup)
    parser.close()
    return "\n".join(line for raw in "".join(parser.parts).splitlines() if (line := clean_text(raw)))


_REQUIRED = {
    "required", "requirements", "minimum requirements", "minimum requirements for this role", "what we require",
    "qualifications", "minimum qualifications", "basic qualifications", "required qualifications",
    "what we're looking for", "what we are looking for", "what we look for", "who you are",
    "what you bring", "you have", "you are", "we're looking for someone who",
    "your qualifications and qualities", "our must haves", "must have",
}
_PREFERRED = {
    "preferred qualifications", "preferred", "nice to have", "bonus", "bonus points", "pluses",
    "what we value", "we prefer", "an ideal candidate has", "not required", "preferred skills",
}
_STOP = {"what we offer", "how to apply", "benefits", "about us", "responsibilities", "what you'll do"}


def qualification_kind(text: str, *, structured: bool = False) -> str:
    heading = clean_text(text).casefold().replace("’", "'").rstrip(":.")
    if heading in _PREFERRED:
        return "preferred"
    if heading in _REQUIRED:
        return "required"
    # Lever also provides explicit, sometimes elaborately worded, list titles.
    if structured:
        if any(key in heading for key in ("preferred", "nice to have", "bonus", "pluses")):
            return "preferred"
        required_keys = ("requirements", "qualifications", "must have", "what we're looking for", "what we are looking for")
        if any(key in heading for key in required_keys):
            return "required"
    return ""


def qualification_sections(text: str, *, bullets_only: bool = False) -> tuple[str, str]:
    """Read successive sections without treating preferred bullets as requirements."""
    sections: dict[str, list[str]] = {"required": [], "preferred": []}
    active = ""
    for raw in text.splitlines():
        line = clean_text(raw)
        if not line:
            continue
        is_bullet = line[0] in "-•*"
        line = line.lstrip("-•* ")
        heading = line.casefold().replace("’", "'").rstrip(":")
        kind = qualification_kind(heading)
        if kind:
            active = kind
        elif (bullets_only and not is_bullet) or heading in _STOP or line.startswith("#"):
            active = ""
        elif active and line:
            optional = re.search(r"\b(?:preferred|nice to have|bonus)\b", line, re.I)
            sections["preferred" if optional else active].append(line)
    return "\n".join(sections["required"]), "\n".join(sections["preferred"])
