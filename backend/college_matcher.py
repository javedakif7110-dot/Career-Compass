"""Engine 2: Top 10 Tamil Nadu College Recommendation Engine.

Matches a student strictly against the 10 selected engineering colleges in
data/colleges.json using:
1. TNEA cutoff (0-200)
2. Recommended engineering courses from Engine 1
3. Annual budget / tuition affordability
4. Previous-year TNEA closing cutoff references (2024-25 OC)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional


DATA_DIR = Path(__file__).resolve().parent.parent / "data"

COMPETITIVENESS_PRIORITY = {
    "Safer": 3,
    "Target": 2,
    "Reach": 1,
}


def load_colleges(colleges_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load the Top 10 Tamil Nadu college dataset and verify count."""
    path = colleges_path or (DATA_DIR / "colleges.json")
    with path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if len(payload.get("colleges", [])) != 10:
        raise ValueError("colleges.json must contain exactly 10 selected colleges.")
    return payload


def classify_competitiveness(student_cutoff: float, reference_cutoff: float) -> Optional[str]:
    """Classify estimated admission competitiveness vs previous-year OC closing cutoff.

    Returns None when the student's cutoff is more than 12 marks below the
    previous-year OC reference cutoff so we never fabricate unrealistic predictions.
    """
    diff = student_cutoff - reference_cutoff
    if diff >= 1.5:
        return "Safer"
    if diff >= -3.0:
        return "Target"
    if diff >= -12.0:
        return "Reach"
    return None


def select_viable_preferred_courses(preferred_courses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep #1 recommended course plus other genuinely compatible courses.

    Prevents low-scoring filler courses (e.g. <45% compatibility or >25 points
    below #1) from matching unrelated branches when a student has a clear
    single-domain profile like Biotechnology.
    """
    if not preferred_courses:
        return []
    top_pct = preferred_courses[0].get("compatibility_percentage", 0)
    viable = [preferred_courses[0]]
    for course in preferred_courses[1:]:
        pct = course.get("compatibility_percentage", 0)
        if pct >= 45 and (top_pct - pct) <= 25:
            viable.append(course)
    return viable


def match_top_10_colleges(
    student_cutoff: float,
    preferred_courses: List[Dict[str, Any]],
    max_annual_budget: int,
    budget_label: str = "",
    colleges_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Match student against the Top 10 Tamil Nadu colleges only."""
    dataset = load_colleges(colleges_path)
    colleges = dataset["colleges"]
    viable_courses = select_viable_preferred_courses(preferred_courses)
    preferred_ids = [c["course_id"] for c in viable_courses]
    course_rank_map = {c["course_id"]: idx for idx, c in enumerate(viable_courses)}
    course_compat_map = {c["course_id"]: c.get("compatibility_percentage", 80) for c in viable_courses}

    matches: List[Dict[str, Any]] = []
    excluded_summary = {
        "course_unavailable": [],
        "over_budget": [],
        "cutoff_gap_too_wide": [],
    }

    for college in colleges:
        branches: Dict[str, Dict[str, Any]] = college["branches"]
        offered_preferred = [cid for cid in preferred_ids if cid in branches]

        if not offered_preferred:
            excluded_summary["course_unavailable"].append(college["name"])
            continue

        if college["annual_fee_min"] > max_annual_budget:
            excluded_summary["over_budget"].append(
                f"{college['name']} (min ~₹{college['annual_fee_min']:,}/yr)"
            )
            continue

        # Evaluate each offered preferred branch and pick the strongest realistic match for this college
        branch_candidates: List[Dict[str, Any]] = []
        for cid in offered_preferred:
            branch_info = branches[cid]
            ref_cutoff = float(branch_info["cutoff_oc"])
            tier = classify_competitiveness(student_cutoff, ref_cutoff)
            if tier is None:
                continue

            compat_pct = course_compat_map.get(cid, 75)
            course_pref_bonus = (len(preferred_ids) - course_rank_map[cid]) * 4.0
            tier_score = COMPETITIVENESS_PRIORITY[tier] * 18.0
            closeness_score = max(-12.0, min(8.0, student_cutoff - ref_cutoff))
            affordability_bonus = _affordability_score(college["annual_fee_min"], max_annual_budget)

            rank_score = (
                tier_score
                + course_pref_bonus
                + (compat_pct * 0.25)
                + closeness_score
                + affordability_bonus
            )

            branch_candidates.append(
                {
                    "course_id": cid,
                    "suitable_branch": branch_info["official_branch_name"],
                    "previous_year_cutoff": ref_cutoff,
                    "competitiveness": tier,
                    "rank_score": rank_score,
                }
            )

        if not branch_candidates:
            best_offered_cutoff = min(float(branches[cid]["cutoff_oc"]) for cid in offered_preferred)
            excluded_summary["cutoff_gap_too_wide"].append(
                f"{college['name']} (lowest preferred branch OC cutoff: {best_offered_cutoff})"
            )
            continue

        branch_candidates.sort(
            key=lambda b: (
                -COMPETITIVENESS_PRIORITY[b["competitiveness"]],
                course_rank_map[b["course_id"]],
                -b["rank_score"],
            )
        )
        chosen = branch_candidates[0]
        alt_branches = [
            f"{b['course_id']} ({b['competitiveness']}, {b['previous_year_cutoff']})"
            for b in branch_candidates[1:]
        ]

        why_text = _build_college_reasoning(
            college=college,
            chosen=chosen,
            student_cutoff=student_cutoff,
            max_annual_budget=max_annual_budget,
            alt_branches=alt_branches,
        )

        matches.append(
            {
                "college_id": college["id"],
                "tnea_code": college["tnea_code"],
                "college_name": college["name"],
                "location": college["location"],
                "institution_type": college["institution_type"],
                "suitable_branch": chosen["suitable_branch"],
                "matched_course_id": chosen["course_id"],
                "previous_year_cutoff": chosen["previous_year_cutoff"],
                "academic_year": college["academic_year"],
                "student_cutoff": student_cutoff,
                "estimated_competitiveness": chosen["competitiveness"],
                "fee_info": college["fee_display"] if college.get("fee_verified") else "Fee structure not verified",
                "annual_fee_min": college["annual_fee_min"],
                "within_budget": college["annual_fee_min"] <= max_annual_budget,
                "why_recommended": why_text,
                "alternative_matching_branches": alt_branches,
                "website": college["website"],
                "_rank_score": round(chosen["rank_score"], 2),
            }
        )

    matches.sort(
        key=lambda m: (
            -COMPETITIVENESS_PRIORITY[m["estimated_competitiveness"]],
            -m["_rank_score"],
            m["annual_fee_min"],
        )
    )

    for idx, item in enumerate(matches, start=1):
        item["rank"] = idx
        item.pop("_rank_score", None)

    no_match_explanation = None
    if not matches:
        no_match_explanation = _build_no_match_explanation(
            student_cutoff=student_cutoff,
            preferred_ids=preferred_ids,
            max_annual_budget=max_annual_budget,
            budget_label=budget_label,
            excluded_summary=excluded_summary,
        )

    return {
        "matches": matches,
        "total_top10_evaluated": len(colleges),
        "matched_count": len(matches),
        "preferred_courses": preferred_ids,
        "student_cutoff": student_cutoff,
        "budget_label": budget_label or f"Up to ₹{max_annual_budget:,}/year",
        "excluded_summary": excluded_summary,
        "no_match_explanation": no_match_explanation,
        "disclaimer": (
            "Estimates compare your cutoff against TNEA 2024 Open Competition (OC) closing marks "
            "and are not admission guarantees. Reserved category (BC/BCM/MBC/SC/SCA/ST) cutoffs are typically lower."
        ),
    }


def _affordability_score(annual_fee_min: int, max_annual_budget: int) -> float:
    """Reward lower-tuition institutions more strongly when budget is tighter."""
    if max_annual_budget <= 0:
        return 0.0
    ratio = annual_fee_min / max_annual_budget
    base = max(0.0, (1.0 - min(ratio, 1.0)) * 10.0)
    # Give extra weight to affordability when budget is below ₹1,00,000
    if max_annual_budget <= 100_000:
        return base * 1.6
    return base * 0.7


def _build_college_reasoning(
    college: Dict[str, Any],
    chosen: Dict[str, Any],
    student_cutoff: float,
    max_annual_budget: int,
    alt_branches: List[str],
) -> str:
    ref = chosen["previous_year_cutoff"]
    tier = chosen["competitiveness"]
    diff = round(student_cutoff - ref, 2)

    if tier == "Safer":
        cutoff_note = f"Your cutoff ({student_cutoff}) is {abs(diff):.2f} marks above the TNEA 2024 OC closing cutoff ({ref})."
    elif tier == "Target":
        if diff >= 0:
            cutoff_note = f"Your cutoff ({student_cutoff}) sits {diff:.2f} marks above the TNEA 2024 OC cutoff ({ref}), making it a competitive target."
        else:
            cutoff_note = f"Your cutoff ({student_cutoff}) is within {abs(diff):.2f} marks of the TNEA 2024 OC cutoff ({ref}), keeping it in a realistic target band."
    else:
        cutoff_note = (
            f"Your cutoff ({student_cutoff}) is {abs(diff):.2f} marks below the TNEA 2024 OC reference ({ref}), "
            f"making it an aspirational reach choice."
        )

    fee_note = (
        f"Its verified TNEA tuition ({college['fee_display']}) fits within your ₹{max_annual_budget:,}/year budget."
    )
    alt_note = f" Other eligible recommended branches here: {', '.join(alt_branches)}." if alt_branches else ""
    return f"Offers your recommended {chosen['course_id']} track. {cutoff_note} {fee_note}{alt_note}"


def _build_no_match_explanation(
    student_cutoff: float,
    preferred_ids: List[str],
    max_annual_budget: int,
    budget_label: str,
    excluded_summary: Dict[str, List[str]],
) -> str:
    reasons: List[str] = []
    if excluded_summary["course_unavailable"]:
        reasons.append(
            f"{len(excluded_summary['course_unavailable'])} of the Top 10 colleges do not offer {', '.join(preferred_ids)}."
        )
    if excluded_summary["over_budget"]:
        reasons.append(
            f"{len(excluded_summary['over_budget'])} college(s) offering your course exceed your {budget_label or f'₹{max_annual_budget:,}/year'} budget."
        )
    if excluded_summary["cutoff_gap_too_wide"]:
        reasons.append(
            f"In {len(excluded_summary['cutoff_gap_too_wide'])} college(s), your cutoff of {student_cutoff}/200 is more than 12 marks below "
            f"last year's Open Competition (OC) closing cutoff for {', '.join(preferred_ids)}."
        )

    joined = " ".join(reasons) if reasons else "No Top 10 colleges satisfied all criteria simultaneously."
    return (
        f"No colleges from the selected Top 10 Tamil Nadu list matched all of your criteria. {joined} "
        "CareerCompass does not invent or substitute unverified colleges. If you belong to BC/BCM/MBC/SC/SCA/ST "
        "categories or are open to scholarships/First Graduate fee waivers or strong Tier-2 TNEA colleges, "
        "you may still have good options."
    )
