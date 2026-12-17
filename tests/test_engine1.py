"""Tests for Engine 1: Course Recommendation Engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.course_recommender import analyze_student_profile, recommend_courses


def test_scenario_1_math_and_programming_student():
    """Scenario 1: Student with strong mathematical and programming interests."""
    answers = {
        "subjects": "Mathematics, Computer Science",
        "skills": "Coding, Logical & Analytical Thinking, Problem Solving",
        "activities": "Programming and Mathematics",
        "fields": "Software, AI, ML & Data Science",
        "careers": "Software Engineer or AI / ML Engineer",
        "learning_style": "Balanced (Theory + Practical)",
    }
    result = recommend_courses(answers)
    top_ids = [c["course_id"] for c in result["top_courses"]]

    assert len(result["top_courses"]) == 3
    assert any(cid in ("CSE", "AI & ML", "AI & DS", "IT") for cid in top_ids)
    assert all(cid in ("CSE", "IT", "AI & DS", "AI & ML") for cid in top_ids)
    assert result["top_courses"][0]["compatibility_percentage"] >= 80
    for course in result["top_courses"]:
        assert course["why_it_suits"]
        assert course["career_opportunities"]
        assert course["matched_interests_and_skills"]


def test_scenario_2_electronics_student():
    """Scenario 2: Student interested in electronics."""
    answers = {
        "subjects": "Physics, Electronics",
        "skills": "Circuit & Hardware Tinkering, Analytical Thinking",
        "activities": "Electronics and Embedded Systems",
        "fields": "Embedded Systems, VLSI & Robotics",
        "careers": "Core Electronics / Chip Design",
        "learning_style": "Mostly Practical / Hands-on",
    }
    result = recommend_courses(answers)
    top_ids = [c["course_id"] for c in result["top_courses"]]

    assert top_ids[0] == "ECE"
    assert "EEE" in top_ids
    assert result["top_courses"][0]["compatibility_percentage"] >= 80


def test_scenario_3_unsure_career_student():
    """Scenario 3: Student unsure about their career still gets reasoned top-3 results."""
    answers = {
        "subjects": "Mathematics, Physics",
        "skills": "Problem Solving, Analytical Thinking",
        "activities": "Problem-solving and designing",
        "fields": "Not sure yet",
        "careers": "Not sure yet — help me explore",
        "learning_style": "Balanced (Theory + Practical)",
    }
    result = recommend_courses(answers)
    profile = result["profile_analysis"]

    assert profile["career_uncertain"] is True
    assert len(result["top_courses"]) == 3
    for course in result["top_courses"]:
        assert course["compatibility_percentage"] > 0
        assert "exploring" in course["why_it_suits"].lower() or len(course["why_it_suits"]) > 30


def test_biotech_and_mechanical_profiles():
    """Verify domain specificity for Biotechnology and Mechanical profiles."""
    bio_answers = {
        "subjects": "Biology, Chemistry",
        "skills": "Lab Research & Bio-analysis",
        "activities": "Science & Lab Experiments",
        "fields": "Genetics, Healthcare & Biotech",
        "careers": "Biotech / Pharma Researcher",
        "learning_style": "Balanced (Theory + Practical)",
    }
    bio_res = recommend_courses(bio_answers)
    assert bio_res["top_courses"][0]["course_id"] == "Biotechnology"

    mech_answers = {
        "subjects": "Physics, Mechanics, Drawing",
        "skills": "Hands-on Mechanical Design, CAD",
        "activities": "Working with Machines and Designing",
        "fields": "Automotive, Aerospace & Manufacturing",
        "careers": "Mechanical / Robotics Engineer",
        "learning_style": "Mostly Practical / Hands-on",
    }
    mech_res = recommend_courses(mech_answers)
    assert mech_res["top_courses"][0]["course_id"] == "Mechanical"


def test_negation_lowers_unwanted_course():
    """Verify negative preferences penalize the disliked domain."""
    answers = {
        "subjects": "Physics, Mathematics",
        "skills": "Analytical Thinking",
        "activities": "Electronics, not interested in programming or coding",
        "fields": "Embedded Systems, Hardware",
        "careers": "Hardware Engineer",
        "learning_style": "Mostly Practical / Hands-on",
    }
    res = recommend_courses(answers)
    assert res["top_courses"][0]["course_id"] == "ECE"
    scores = {c["course_id"]: c["compatibility_percentage"] for c in res["all_scores"]}
    assert scores["ECE"] > scores["CSE"]


def test_profile_analyzer_extracts_all_dimensions():
    profile = analyze_student_profile({
        "subjects": "Mathematics, Physics",
        "skills": "Coding, Logical Thinking",
        "activities": "Programming",
        "fields": "AI & Data Science",
        "careers": "Data Scientist",
        "learning_style": "Practical",
    })
    assert "Mathematics" in profile["preferred_subjects"]
    assert "Coding" in profile["skills"]
    assert profile["learning_preference"] == "Practical & hands-on learning"
