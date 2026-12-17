"""Tests for Engine 2: Top 10 Tamil Nadu College Recommendation Engine and Validators."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.college_matcher import classify_competitiveness, load_colleges, match_top_10_colleges
from backend.validators import validate_budget_input, validate_tnea_cutoff, validate_yes_no


def test_dataset_has_exact_top_10_colleges():
    data = load_colleges()
    assert len(data["colleges"]) == 10
    for col in data["colleges"]:
        assert col["name"]
        assert col["location"]
        assert col["academic_year"]
        assert col["website"].startswith("https://")
        assert col["fee_verified"] is True
        assert col["branches"]


def test_scenario_4_high_tnea_cutoff():
    """Scenario 4: Student with a high TNEA cutoff (198.5) gets Safer/Target/Reach across Top 10."""
    preferred = [
        {"course_id": "CSE", "compatibility_percentage": 95},
        {"course_id": "IT", "compatibility_percentage": 90},
        {"course_id": "AI & DS", "compatibility_percentage": 88},
    ]
    res = match_top_10_colleges(student_cutoff=198.5, preferred_courses=preferred, max_annual_budget=200_000)

    assert res["matched_count"] == 10
    ceg = next(m for m in res["matches"] if m["college_id"] == "ceg")
    assert ceg["estimated_competitiveness"] in ("Target", "Safer")
    gct = next(m for m in res["matches"] if m["college_id"] == "gct")
    assert gct["estimated_competitiveness"] == "Safer"


def test_scenario_5_low_tnea_cutoff():
    """Scenario 5: Student with a comparatively low TNEA cutoff gets honest empty result & explanation."""
    preferred = [
        {"course_id": "CSE", "compatibility_percentage": 92},
        {"course_id": "AI & ML", "compatibility_percentage": 89},
        {"course_id": "IT", "compatibility_percentage": 87},
    ]
    res = match_top_10_colleges(student_cutoff=155.0, preferred_courses=preferred, max_annual_budget=200_000)

    assert res["matched_count"] == 0
    assert res["matches"] == []
    assert res["no_match_explanation"]
    assert "does not invent" in res["no_match_explanation"].lower()


def test_scenario_6_limited_budget():
    """Scenario 6: Limited budget (₹40,000) excludes high-fee private colleges and ranks affordable ones."""
    preferred = [
        {"course_id": "CSE", "compatibility_percentage": 94},
        {"course_id": "ECE", "compatibility_percentage": 86},
        {"course_id": "EEE", "compatibility_percentage": 80},
    ]
    res = match_top_10_colleges(student_cutoff=196.0, preferred_courses=preferred, max_annual_budget=40_000)

    matched_ids = {m["college_id"] for m in res["matches"]}
    assert "gct" in matched_ids
    assert "tce" in matched_ids
    assert "psg_tech" in matched_ids
    assert "cit_cbe" in matched_ids
    assert "psg_itech" not in matched_ids
    assert "kct" not in matched_ids
    assert len(res["excluded_summary"]["over_budget"]) > 0


def test_scenario_8_course_unavailable_in_some_colleges():
    """Scenario 8: Biotechnology is only offered at PSG Tech, GCT, and KCT among Top 10."""
    preferred = [
        {"course_id": "Biotechnology", "compatibility_percentage": 95},
    ]
    res = match_top_10_colleges(student_cutoff=188.0, preferred_courses=preferred, max_annual_budget=200_000)

    matched_ids = {m["college_id"] for m in res["matches"]}
    assert matched_ids <= {"psg_tech", "gct", "kct"}
    assert "gct" in matched_ids
    assert "kct" in matched_ids
    assert "ceg" not in matched_ids
    assert "mit" not in matched_ids
    assert len(res["excluded_summary"]["course_unavailable"]) == 7


def test_validators():
    assert validate_tnea_cutoff("192.5").value == 192.5
    assert validate_tnea_cutoff("0").value == 0.0
    assert validate_tnea_cutoff("200").value == 200.0
    assert not validate_tnea_cutoff("-5").is_valid
    assert not validate_tnea_cutoff("205").is_valid
    assert not validate_tnea_cutoff("abc").is_valid

    assert validate_yes_no("Yes, check my eligibility").value is True
    assert validate_yes_no("No, maybe later").value is False
    assert not validate_yes_no("maybe").is_valid

    assert validate_budget_input("Below ₹50,000").value["max_annual_inr"] == 50_000
    assert validate_budget_input("1.2 lakhs").value["max_annual_inr"] == 120_000
    assert validate_budget_input("75000").value["max_annual_inr"] == 75_000
    assert not validate_budget_input("-1000").is_valid

    assert classify_competitiveness(197.0, 195.0) == "Safer"
    assert classify_competitiveness(194.0, 195.0) == "Target"
    assert classify_competitiveness(188.0, 195.0) == "Reach"
    assert classify_competitiveness(170.0, 195.0) is None
