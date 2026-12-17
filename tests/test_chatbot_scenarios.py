"""End-to-end FastAPI chatbot scenario tests covering all 8 required scenarios."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.main import app


client = TestClient(app)


def _complete_engine1(messages):
    res = client.post("/api/chat/start")
    assert res.status_code == 200
    data = res.json()
    sid = data["session_id"]
    assert data["state"] == "COURSE_Q1_SUBJECTS"

    for msg in messages:
        resp = client.post("/api/chat/message", json={"session_id": sid, "message": msg})
        assert resp.status_code == 200
        data = resp.json()
        # Handle optional adaptive follow-up if triggered
        if data["state"] == "COURSE_FOLLOWUP":
            resp2 = client.post(
                "/api/chat/message",
                json={"session_id": sid, "message": data["suggestions"][0]},
            )
            assert resp2.status_code == 200
            data = resp2.json()
    return sid, data


def test_frontend_and_metadata_endpoints():
    assert client.get("/api/health").json()["status"] == "ok"
    meta = client.get("/api/metadata").json()
    assert meta["courses_count"] == 9
    assert meta["colleges_count"] == 10
    assert client.get("/").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200


def test_e2e_scenario_1_and_4_math_programming_high_cutoff():
    """Scenarios 1 & 4: Strong math & programming + high TNEA cutoff (198.5)."""
    sid, data = _complete_engine1([
        "Mathematics & Computer Science",
        "Coding & Logical Thinking",
        "Mathematics & Data Analysis",
        "Software, Web & Cloud",
        "Software / Full-Stack Engineer",
        "Balanced (Theory + Practical)",
    ])
    assert data["state"] == "COLLEGE_PERMISSION"
    top_ids = [c["course_id"] for c in data["course_recommendations"]["top_courses"]]
    assert any(cid in ("CSE", "IT", "AI & DS", "AI & ML") for cid in top_ids)

    # Yes, check eligibility
    data = client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."}).json()
    assert data["state"] == "COLLEGE_CUTOFF"

    # Cutoff validation check before valid value
    bad = client.post("/api/chat/message", json={"session_id": sid, "message": "210"}).json()
    assert bad["state"] == "COLLEGE_CUTOFF"
    assert bad["validation_error"] is not None

    data = client.post("/api/chat/message", json={"session_id": sid, "message": "198.5"}).json()
    assert data["state"] == "COLLEGE_LOCATION"

    data = client.post("/api/chat/message", json={"session_id": sid, "message": "Yes."}).json()
    assert data["state"] == "COLLEGE_BUDGET"

    data = client.post("/api/chat/message", json={"session_id": sid, "message": "₹1,50,000+"}).json()
    assert data["state"] == "COMPLETE"
    assert data["progress"]["percentage"] == 100
    assert data["college_recommendations"]["matched_count"] >= 8
    # Only Top 10 colleges
    assert data["college_recommendations"]["total_top10_evaluated"] == 10


def test_e2e_scenario_2_electronics_and_permission_no():
    """Scenario 2 + Step 0 No: Electronics student skips college recommendation cleanly."""
    sid, data = _complete_engine1([
        "Physics & Electronics",
        "Circuit & Hardware Tinkering",
        "Electronics & Embedded Systems",
        "Embedded Systems, VLSI & Robotics",
        "Core Electronics / Chip Design",
        "Mostly Practical / Hands-on",
    ])
    assert data["course_recommendations"]["top_courses"][0]["course_id"] == "ECE"

    data = client.post("/api/chat/message", json={"session_id": sid, "message": "No, maybe later."}).json()
    assert data["state"] == "COMPLETE"
    assert data["college_recommendations"] is None
    assert len(data["course_recommendations"]["top_courses"]) == 3


def test_e2e_scenario_3_unsure_career_triggers_followup():
    """Scenario 3: Student unsure about career gets adaptive follow-up and reasoned top 3."""
    res = client.post("/api/chat/start").json()
    sid = res["session_id"]
    answers = [
        "Mathematics & Physics",
        "Analytical Problem-Solving",
        "Problem-solving and designing",
        "Not sure yet",
        "Not sure yet — help me explore",
        "Balanced (Theory + Practical)",
    ]
    for msg in answers:
        data = client.post("/api/chat/message", json={"session_id": sid, "message": msg}).json()

    assert data["state"] == "COURSE_FOLLOWUP"
    data = client.post(
        "/api/chat/message",
        json={"session_id": sid, "message": "Training AI models & analyzing patterns in data"},
    ).json()
    assert data["state"] == "COLLEGE_PERMISSION"
    assert len(data["course_recommendations"]["top_courses"]) == 3


def test_e2e_scenario_5_low_tnea_cutoff():
    """Scenario 5: Low TNEA cutoff (152) yields 0 matches with honest explanation."""
    sid, _ = _complete_engine1([
        "Mathematics & Computer Science",
        "Coding & Logical Thinking",
        "Programming & Problem-Solving",
        "Software, Web & Cloud",
        "Software / Full-Stack Engineer",
        "Balanced (Theory + Practical)",
    ])
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."})
    client.post("/api/chat/message", json={"session_id": sid, "message": "152"})
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes."})
    data = client.post("/api/chat/message", json={"session_id": sid, "message": "₹1,00,000 – ₹1,50,000"}).json()

    assert data["state"] == "COMPLETE"
    assert data["college_recommendations"]["matched_count"] == 0
    assert data["college_recommendations"]["no_match_explanation"]


def test_e2e_scenario_6_limited_budget():
    """Scenario 6: Limited budget filters out expensive private institutions."""
    sid, _ = _complete_engine1([
        "Mathematics & Computer Science",
        "Coding & Logical Thinking",
        "Programming & Problem-Solving",
        "Software, Web & Cloud",
        "Software / Full-Stack Engineer",
        "Balanced (Theory + Practical)",
    ])
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."})
    client.post("/api/chat/message", json={"session_id": sid, "message": "195.5"})
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes."})
    data = client.post("/api/chat/message", json={"session_id": sid, "message": "Below ₹50,000"}).json()

    matches = data["college_recommendations"]["matches"]
    assert all(m["annual_fee_min"] <= 50_000 for m in matches)
    assert any(m["college_id"] == "gct" for m in matches)


def test_e2e_scenario_7_outside_tamil_nadu():
    """Scenario 7: Student does not want Tamil Nadu colleges."""
    sid, _ = _complete_engine1([
        "Physics & Mechanics",
        "Hands-on Mechanical Design",
        "Working with Machines",
        "Automotive, Aerospace & Manufacturing",
        "Mechanical / Robotics Engineer",
        "Mostly Practical / Hands-on",
    ])
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."})
    client.post("/api/chat/message", json={"session_id": sid, "message": "190"})
    data = client.post("/api/chat/message", json={"session_id": sid, "message": "No."}).json()

    assert data["state"] == "COMPLETE"
    assert data["college_recommendations"] is None
    assert "only the selected Top 10 engineering colleges in Tamil Nadu" in data["bot_messages"][0]


def test_e2e_scenario_8_course_unavailable_in_some_colleges():
    """Scenario 8: Biotechnology student only sees Top 10 colleges that actually offer Biotechnology."""
    sid, data = _complete_engine1([
        "Biology & Chemistry",
        "Lab Research & Bio-analysis",
        "Science & Lab Experiments",
        "Genetics, Healthcare & Biotech",
        "Biotech / Pharma Researcher",
        "Balanced (Theory + Practical)",
    ])
    assert data["course_recommendations"]["top_courses"][0]["course_id"] == "Biotechnology"

    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."})
    client.post("/api/chat/message", json={"session_id": sid, "message": "188"})
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes."})
    data = client.post("/api/chat/message", json={"session_id": sid, "message": "₹1,50,000+"}).json()

    matched_ids = {m["college_id"] for m in data["college_recommendations"]["matches"]}
    assert "ceg" not in matched_ids
    assert "mit" not in matched_ids
    assert "gct" in matched_ids or "kct" in matched_ids or "psg_tech" in matched_ids


def test_edit_answer_and_restart():
    """Verify inline answer editing recomputes recommendations and restart resets session."""
    sid, _ = _complete_engine1([
        "Mathematics & Computer Science",
        "Coding & Logical Thinking",
        "Programming & Problem-Solving",
        "Software, Web & Cloud",
        "Software / Full-Stack Engineer",
        "Balanced (Theory + Practical)",
    ])
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes, check my eligibility."})
    client.post("/api/chat/message", json={"session_id": sid, "message": "198"})
    client.post("/api/chat/message", json={"session_id": sid, "message": "Yes."})
    done = client.post("/api/chat/message", json={"session_id": sid, "message": "₹1,50,000+"}).json()
    assert done["college_recommendations"]["matched_count"] >= 8

    # Edit cutoff down to 150 -> should recompute college recommendations to 0
    edited = client.post(
        "/api/chat/edit",
        json={"session_id": sid, "step_id": "COLLEGE_CUTOFF", "new_value": "150"},
    ).json()
    assert edited["college_recommendations"]["matched_count"] == 0

    # Restart resets back to Q1 with new session id
    restarted = client.post("/api/chat/restart", json={"session_id": sid}).json()
    assert restarted["session_id"] != sid
    assert restarted["state"] == "COURSE_Q1_SUBJECTS"
    assert restarted["recorded_answers"] == []
