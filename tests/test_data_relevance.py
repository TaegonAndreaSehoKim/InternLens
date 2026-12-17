"""Role distinctions, review ordering and reproducible retrieval evaluation."""

import json
from datetime import datetime, timezone

import pytest

from scripts.compare_role_embeddings import DATA_GOALS, FIXTURES, evaluate, metrics, minilm
from src.preprocessing.resume_parser import parse_resume_text
from src.ranking.baseline_scorer import ranking_sort_key
from src.ranking.eligibility import application_deadline
from src.ranking.evidence import duties_text
from src.ranking.semantics import DIRECT_ROLE_THRESHOLD, align, goal


def assess(title, description="", target="Data Engineering Intern", requirements=""):
    return align((goal(target),), title, duties_text({"description": description}), requirements, shared=3)


@pytest.mark.parametrize("title", [
    "Software Engineer Intern, Data Infra", "Data Engineer Intern – Cloud Platform, ML and AI",
    "Analytics Engineer Intern", "Business Intelligence Developer Intern", "Data Pipeline Intern",
])
def test_specialty_wins_over_broad_platform_or_model_keywords(title):
    match = assess(title)
    assert match.family == "Data engineering"
    assert match.score >= DIRECT_ROLE_THRESHOLD


def test_data_duties_need_more_than_a_tool_or_an_academic_field():
    strong = assess("Intern, Data Management", "Build data pipelines to process customer transactions.")
    weak = assess("Intern, Data Management", requirements="Degree in data science. SQL, data pipelines.")
    assert strong.family == "Data engineering"
    assert weak.family == "Other" and weak.score < DIRECT_ROLE_THRESHOLD
    for role in ("Data Center Engineer Intern", "Data Centre Engineer Intern"):
        assert assess(role, "Maintain cooling equipment for servers.").mismatch
    assert assess("Machine Learning Engineer Intern").score < assess("Data Scientist Intern").score


def test_business_analysis_requires_work_evidence_and_can_cross_industries():
    title = "Inventory Analyst Intern"
    work = "Track weekly trends. Define product KPIs and visualize metrics in dashboards."
    target = "Data Analyst Intern"
    result = assess(title, work, target)
    assert result.supported_analysis
    assert result.score >= DIRECT_ROLE_THRESHOLD
    assert "reporting" in result.reason
    assert not assess(title, "Build a dashboard.", target).supported_analysis
    assert assess("Financial Data Analyst Intern", work, target).family == "Analytics"
    assert assess("Research Analytics Intern", "Research behavior patterns.", target).score < .75


def test_import_adds_data_platform_and_business_intelligence_goals():
    parsed = parse_resume_text("Seeking data platform and business intelligence internships.")
    assert {"Data Engineering Intern", "Business Intelligence Intern"} <= set(parsed["preferred_roles"])


def test_explicit_job_post_close_includes_full_ordinal_day():
    assert application_deadline({
        "description": "This job post is scheduled to close on January 18th, 2027.",
    }) == datetime(2027, 1, 19, tzinfo=timezone.utc)
    assert application_deadline({"description": "Our office will close on January 18th, 2027."}) is None


def test_review_tie_prefers_direct_work_but_does_not_bypass_priority():
    adjacent = {"title": "A", "priority_score": 69., "score": 86., "action_label": "Apply Later",
                "blocking_issues": [], "component_scores": {"role_score": .60}}
    direct = dict(adjacent, title="B", score=78., component_scores={"role_score": 1.})
    assert ranking_sort_key(direct) < ranking_sort_key(adjacent)
    assert ranking_sort_key(dict(direct, priority_score=68.9)) > ranking_sort_key(adjacent)


def test_graded_retrieval_rewards_early_hits_and_does_not_drop_candidates():
    labels = {"a": 2, "b": 1, "c": 0}
    ideal = metrics({"a": 1., "b": .6, "c": .2}, labels, 2)
    worse = metrics({"b": 2., "a": 1., "c": 1.}, labels, 2)
    assert ideal == {"direct": 1, "ndcg": 1., "top": ["a", "b"]}
    assert worse["top"] == ["b", "a"] and 0 < worse["ndcg"] < 1
    with pytest.raises(ValueError, match="complete"):
        metrics({"a": .1}, labels, 2)
    with pytest.raises(ValueError, match="63 labeled"):
        evaluate([])


def test_graded_panels_are_disjoint_and_fictional_evaluation_is_offline():
    ids = set()
    for filename, count in (("role_labels", 28), ("data_labels", 35), ("data_holdout", 24)):
        rows = json.loads((FIXTURES / f"{filename}.json").read_text(encoding="utf-8-sig"))
        keys = {r["job_id"] for r in rows}
        assert len(keys) == len(rows) == count and ids.isdisjoint(keys)
        ids |= keys
        if filename != "role_labels":
            for name in DATA_GOALS:
                assert {row[name] for row in rows} == {0, 1, 2}
                assert sum(row[name] == 2 for row in rows) >= 5
    report = evaluate([], holdout_only=True)
    assert list(report) == ["holdout"]
    assert set(report["holdout"]["goals"]) == DATA_GOALS.keys()
    for model in report["holdout"]["goals"].values():
        assert set(model) == {"rules_esa", "esa"}
        assert len(model["rules_esa"]["top"]) == 5


def test_refuse_unknown_model_files_before_loading_inference_runtime(tmp_path):
    (tmp_path / "model.onnx").write_bytes(b"unexpected")
    with pytest.raises(ValueError, match="Unexpected file content"):
        minilm(tmp_path, ["public job title"])
