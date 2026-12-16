"""Explicit labels and direct offers shared by collection and ranking."""

import re


INTERNSHIP_LABEL = re.compile(
    r"\b(?:intern(?:ship)?s?|co[-‐‑– ]?op|praktikum|praktikant(?:in)?|stagiaire|"
    r"stage (?:en|de)|estágio|estagiári[oa]|prácticas|becari[oa]|pasante)\b|^stage\s*[–:-]"
    r"|인턴|실습생|インターン|实习|實習",
    re.I,
)

INTERNSHIP_OFFER = re.compile(
    r"\b(?:this (?:role|position|opportunity) is |this is |we (?:are )?offer(?:ing)? )"
    r"an? (?:(?:paid|unpaid|summer|fall|spring|winter|full[- ]time|\d+[- ](?:week|month)) ){0,3}"
    r"(?:internship|co[- ]?op)\b"
    r"|(?:(?:^|[.!?] )as an? |\bwe(?:'re| are) (?:seeking|looking for|hiring) an? )"
    r"(?:[\w-]+ ){0,4}intern\b"
    r"|\b(?:during|in) this internship\b",
    re.I,
)
