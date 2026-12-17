"""Engine 1: Course Recommendation Engine for CareerCompass.

Collects student preferences across 6 core dimensions (plus optional adaptive
follow-up), analyzes the student's profile, computes weighted compatibility
scores against courses in data/courses.json, and produces explained top-3
recommendations.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DIMENSION_WEIGHTS: Dict[str, float] = {
    "fields": 0.26,
    "careers": 0.24,
    "activities": 0.20,
    "subjects": 0.15,
    "skills": 0.10,
    "learning_style": 0.05,
}

# Semantic expansion so natural phrases map cleanly onto course keywords
SYNONYM_EXPANSIONS: Dict[str, List[str]] = {
    "maths": ["mathematics", "math", "statistics"],
    "math": ["mathematics", "statistics"],
    "mathematics": ["math", "statistics"],
    "coding": ["programming", "software", "developer", "algorithms"],
    "programming": ["coding", "software", "algorithms", "developer"],
    "software": ["coding", "programming", "web", "app"],
    "full stack": ["full-stack", "web", "software", "developer"],
    "web development": ["web", "software", "app", "full-stack"],
    "artificial intelligence": ["ai", "ml", "machine learning", "deep learning"],
    "machine learning": ["ml", "ai", "deep learning", "data"],
    "data science": ["data", "statistics", "analytics", "ai"],
    "circuits": ["circuit", "electronics", "hardware"],
    "circuit": ["electronics", "hardware"],
    "chips": ["chip", "vlsi", "semiconductor", "electronics"],
    "chip design": ["chip", "vlsi", "semiconductor", "electronics"],
    "embedded": ["embedded", "iot", "electronics", "hardware"],
    "robotics": ["robotics", "mechatronics", "embedded", "machines"],
    "power": ["power", "electrical", "energy", "ev"],
    "electric vehicle": ["ev", "electrical", "power", "automotive"],
    "evs": ["ev", "electrical", "power"],
    "machines": ["machines", "mechanical", "automotive", "manufacturing"],
    "mechanical": ["machines", "mechanics", "cad", "manufacturing"],
    "cars": ["automotive", "machines", "mechanical"],
    "aerospace": ["aerospace", "mechanical", "design"],
    "construction": ["construction", "civil", "structural", "infrastructure"],
    "buildings": ["construction", "civil", "structural", "architecture"],
    "smart cities": ["smart cities", "civil", "urban", "infrastructure"],
    "biology": ["biology", "bio", "genetics", "healthcare", "lab"],
    "chemistry": ["chemistry", "lab", "biotech", "pharma"],
    "genetics": ["genetics", "biotech", "bio", "healthcare"],
    "healthcare": ["healthcare", "biotech", "medical", "pharma"],
    "practical": ["practical", "hands-on"],
    "hands-on": ["practical"],
    "theoretical": ["theoretical", "research"],
    "balanced": ["balanced"],
    "both": ["balanced"],
}

UNSURE_PHRASES = (
    "not sure",
    "unsure",
    "don't know",
    "dont know",
    "confused",
    "help me explore",
    "no idea",
    "undecided",
    "anything",
    "explore",
)

NEGATION_PATTERNS = [
    r"(?:don't|do not|dont|never|dislike|hate|avoid|not interested in|no interest in|not good at)\s+([a-z0-9\s,&/-]+?)(?:[.;]|$|\band\s+i\s+like\b|\bbut\b)",
]


def load_courses(courses_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Load the engineering course catalog from JSON."""
    path = courses_path or (DATA_DIR / "courses.json")
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload["courses"]


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _extract_negative_terms(text: str) -> List[str]:
    norm = _normalize_text(text)
    negatives: List[str] = []
    for pattern in NEGATION_PATTERNS:
        for match in re.findall(pattern, norm):
            negatives.append(match.strip())
    return negatives


def _expand_tokens(text: str) -> str:
    """Append canonical synonyms so natural phrasing matches keyword weights."""
    norm = _normalize_text(text)
    extra: List[str] = []
    for phrase, expansions in SYNONYM_EXPANSIONS.items():
        if re.search(rf"\b{re.escape(phrase)}\b", norm):
            extra.extend(expansions)
    if not extra:
        return norm
    return f"{norm} {' '.join(extra)}"


def is_unsure_response(text: str) -> bool:
    """Return True when the student indicates uncertainty about their career or field."""
    norm = _normalize_text(text)
    return any(p in norm for p in UNSURE_PHRASES)


def analyze_student_profile(answers: Dict[str, str]) -> Dict[str, Any]:
    """Extract structured interests, skills, subjects, career goals, and strengths."""
    subjects_raw = answers.get("subjects", "")
    skills_raw = answers.get("skills", "")
    activities_raw = answers.get("activities", "")
    fields_raw = answers.get("fields", "")
    career_raw = answers.get("careers", "")
    learning_raw = answers.get("learning_style", "")
    followup_raw = answers.get("followup", "")

    def split_items(val: str) -> List[str]:
        parts = [p.strip(" .") for p in re.split(r"[,/&;]|\band\b", val) if p.strip(" .")]
        return parts[:5]

    preferred_subjects = split_items(subjects_raw)
    existing_skills = split_items(skills_raw)

    interests_pool = []
    for src in (activities_raw, fields_raw, followup_raw):
        if src and not is_unsure_response(src):
            interests_pool.extend(split_items(src))

    # Deduplicate preserving order
    seen = set()
    interests: List[str] = []
    for item in interests_pool:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            interests.append(item)

    career_uncertain = is_unsure_response(career_raw)
    career_goals = ["Exploring engineering paths"] if career_uncertain else split_items(career_raw)

    strengths = []
    for s in existing_skills + split_items(activities_raw):
        if s and s.lower() not in {x.lower() for x in strengths} and not is_unsure_response(s):
            strengths.append(s)

    learning_norm = _normalize_text(learning_raw)
    if "practical" in learning_norm or "hands" in learning_norm:
        learning_pref = "Practical & hands-on learning"
    elif "theoretical" in learning_norm or "research" in learning_norm:
        learning_pref = "Theoretical & research-oriented learning"
    else:
        learning_pref = "Balanced theory and practical learning"

    return {
        "interests": interests or ["General problem solving & technology"],
        "skills": existing_skills or ["Analytical thinking"],
        "preferred_subjects": preferred_subjects or ["STEM fundamentals"],
        "career_goals": career_goals,
        "technical_strengths": strengths[:5] or ["Problem-solving"],
        "learning_preference": learning_pref,
        "career_uncertain": career_uncertain,
    }


def _score_dimension(
    user_text: str,
    dim_weights: Dict[str, float],
    negated_segments: List[str],
) -> tuple[float, List[str]]:
    """Score one answer dimension against a course's keyword weight table."""
    if not user_text:
        return 0.0, []

    if is_unsure_response(user_text):
        # Neutral baseline for undecided answers so other dimensions drive the match
        return 0.35, []

    expanded = _expand_tokens(user_text)
    matched_terms: List[str] = []
    best_weight = 0.0
    sum_weights = 0.0
    penalty = 0.0

    for kw, weight in dim_weights.items():
        pattern = rf"\b{re.escape(kw.lower())}\b"
        if any(re.search(pattern, neg) for neg in negated_segments):
            penalty += weight * 0.45
            continue
        if re.search(pattern, expanded):
            matched_terms.append(kw)
            best_weight = max(best_weight, weight)
            sum_weights += weight

    if not matched_terms:
        return max(0.0, 0.05 - penalty), []

    # Combine peak match strength with breadth of matches, capped at 1.0
    raw = min(1.0, best_weight * 0.78 + min(sum_weights - best_weight, 1.0) * 0.25)
    return max(0.0, raw - penalty), matched_terms


def _score_learning_style(user_text: str, style_weights: Dict[str, float]) -> float:
    norm = _normalize_text(user_text)
    if not norm:
        return style_weights.get("balanced", 0.8)
    if "practical" in norm or "hands" in norm:
        return style_weights.get("practical", 0.8)
    if "theoretical" in norm or "research" in norm:
        return style_weights.get("theoretical", 0.7)
    return style_weights.get("balanced", 0.9)


def recommend_courses(
    answers: Dict[str, str],
    top_n: int = 3,
    courses_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Score all engineering courses and return the top N explained matches."""
    courses = load_courses(courses_path)
    profile = analyze_student_profile(answers)

    # Combine optional adaptive followup text into fields & careers to refine signals
    followup = answers.get("followup", "")
    dim_inputs = {
        "subjects": answers.get("subjects", ""),
        "skills": answers.get("skills", ""),
        "activities": answers.get("activities", ""),
        "fields": f"{answers.get('fields', '')} {followup}".strip(),
        "careers": f"{answers.get('careers', '')} {followup}".strip(),
    }

    all_negatives = []
    for txt in dim_inputs.values():
        all_negatives.extend(_extract_negative_terms(txt))

    scored: List[Dict[str, Any]] = []

    for course in courses:
        weights_map = course["weights"]
        dimension_scores: Dict[str, float] = {}
        matched_signals: List[str] = []

        for dim in ("subjects", "skills", "activities", "fields", "careers"):
            dim_score, terms = _score_dimension(dim_inputs[dim], weights_map.get(dim, {}), all_negatives)
            dimension_scores[dim] = dim_score
            matched_signals.extend(terms)

        dimension_scores["learning_style"] = _score_learning_style(
            answers.get("learning_style", ""),
            weights_map.get("learning_style", {}),
        )

        weighted_sum = sum(
            dimension_scores[dim] * DIMENSION_WEIGHTS[dim]
            for dim in DIMENSION_WEIGHTS
        )

        # Normalize to a realistic 35% - 98% range when signals match, keeping relative ordering strict
        raw_pct = round(weighted_sum * 100, 1)
        compatibility_pct = min(98, max(25, round(raw_pct)))

        # Deduplicate matched terms cleanly for display
        unique_matches: List[str] = []
        for m in matched_signals:
            label = m.title() if len(m) > 3 else m.upper()
            if label.lower() not in {u.lower() for u in unique_matches}:
                unique_matches.append(label)

        why_text = _build_course_reasoning(course, profile, dimension_scores, unique_matches)

        scored.append(
            {
                "course_id": course["id"],
                "course_name": course["name"],
                "short_name": course["short_name"],
                "degree": course["degree"],
                "compatibility_percentage": compatibility_pct,
                "raw_score": round(weighted_sum, 4),
                "dimension_breakdown": {k: round(v * 100, 1) for k, v in dimension_scores.items()},
                "why_it_suits": why_text,
                "matched_interests_and_skills": _collect_relevant_profile_items(profile, unique_matches),
                "career_opportunities": course["career_opportunities"],
                "summary": course["summary"],
            }
        )

    scored.sort(key=lambda c: (-c["raw_score"], -c["compatibility_percentage"], c["course_name"]))

    return {
        "profile_analysis": profile,
        "top_courses": scored[:top_n],
        "all_scores": [
            {
                "course_id": c["course_id"],
                "course_name": c["course_name"],
                "compatibility_percentage": c["compatibility_percentage"],
            }
            for c in scored
        ],
    }


def _collect_relevant_profile_items(profile: Dict[str, Any], matched_terms: List[str]) -> List[str]:
    items: List[str] = []
    for candidate in matched_terms[:4] + profile["preferred_subjects"][:2] + profile["skills"][:2]:
        clean = candidate.strip()
        if clean and clean.lower() not in {i.lower() for i in items}:
            items.append(clean)
    return items[:6]


def _build_course_reasoning(
    course: Dict[str, Any],
    profile: Dict[str, Any],
    dimension_scores: Dict[str, float],
    matched_terms: List[str],
) -> str:
    strongest_dims = sorted(
        [(k, v) for k, v in dimension_scores.items() if k != "learning_style"],
        key=lambda x: -x[1],
    )
    dim_labels = {
        "fields": "technical field interests",
        "careers": "career aspirations",
        "activities": "enjoyed activities",
        "subjects": "favorite subjects",
        "skills": "core strengths",
    }

    top_dims = [dim_labels[d] for d, score in strongest_dims[:2] if score >= 0.45]
    subjects_str = ", ".join(profile["preferred_subjects"][:2])
    skills_str = ", ".join(profile["skills"][:2])

    if matched_terms:
        terms_str = ", ".join(matched_terms[:4])
        if profile["career_uncertain"]:
            return (
                f"{course['name']} aligns closely with your interest in {terms_str}, your favorite subjects "
                f"({subjects_str}), and your strengths in {skills_str}. Even while you are exploring career paths, "
                f"this program keeps versatile options open across {', '.join(course['career_opportunities'][:2])} "
                f"and fits your preference for {profile['learning_preference'].lower()}."
            )
        reason_focus = " and ".join(top_dims) if top_dims else "academic and technical profile"
        return (
            f"Strong alignment across your {reason_focus}, especially around {terms_str}. "
            f"Your enjoyment of {subjects_str} and skills in {skills_str} match the core curriculum of "
            f"{course['short_name']}, while supporting your {profile['learning_preference'].lower()} style."
        )

    return (
        f"Recommended as a balanced engineering option matching your background in {subjects_str} "
        f"and {skills_str}, offering broad career mobility in {course['career_opportunities'][0]}."
    )
