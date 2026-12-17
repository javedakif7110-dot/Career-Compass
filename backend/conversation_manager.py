"""Conversation state machine and session manager for CareerCompass."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from backend.college_matcher import match_top_10_colleges
from backend.course_recommender import is_unsure_response, recommend_courses
from backend.validators import (
    validate_budget_input,
    validate_text_response,
    validate_tnea_cutoff,
    validate_yes_no,
)


ENGINE1_STEPS = [
    "COURSE_Q1_SUBJECTS",
    "COURSE_Q2_SKILLS",
    "COURSE_Q3_ACTIVITIES",
    "COURSE_Q4_FIELDS",
    "COURSE_Q5_CAREERS",
    "COURSE_Q6_LEARNING",
]

STEP_TO_FIELD = {
    "COURSE_Q1_SUBJECTS": "subjects",
    "COURSE_Q2_SKILLS": "skills",
    "COURSE_Q3_ACTIVITIES": "activities",
    "COURSE_Q4_FIELDS": "fields",
    "COURSE_Q5_CAREERS": "careers",
    "COURSE_Q6_LEARNING": "learning_style",
    "COURSE_FOLLOWUP": "followup",
    "COLLEGE_PERMISSION": "wants_college_check",
    "COLLEGE_CUTOFF": "tnea_cutoff",
    "COLLEGE_LOCATION": "prefer_tamil_nadu",
    "COLLEGE_BUDGET": "budget",
}

STEP_LABELS = {
    "COURSE_Q1_SUBJECTS": "Favorite Subjects",
    "COURSE_Q2_SKILLS": "Strongest Skills",
    "COURSE_Q3_ACTIVITIES": "Enjoyed Activities",
    "COURSE_Q4_FIELDS": "Technical Fields",
    "COURSE_Q5_CAREERS": "Career Goal",
    "COURSE_Q6_LEARNING": "Learning Style",
    "COURSE_FOLLOWUP": "Follow-up Clarification",
    "COLLEGE_PERMISSION": "Top 10 TN Check",
    "COLLEGE_CUTOFF": "TNEA Cutoff",
    "COLLEGE_LOCATION": "Tamil Nadu Preference",
    "COLLEGE_BUDGET": "Annual Budget",
    "COMPLETE": "Assessment Complete",
}

QUESTION_CONFIG: Dict[str, Dict[str, Any]] = {
    "COURSE_Q1_SUBJECTS": {
        "question": "Which subjects do you enjoy the most?",
        "suggestions": [
            "Mathematics & Computer Science",
            "Physics & Electronics",
            "Mathematics & Physics",
            "Biology & Chemistry",
            "Engineering Drawing & Mechanics",
        ],
        "input_type": "text",
        "placeholder": "Type your favorite subjects or pick an option above...",
    },
    "COURSE_Q2_SKILLS": {
        "question": "What are your strongest skills?",
        "suggestions": [
            "Coding & Logical Thinking",
            "Data & Analytical Problem-Solving",
            "Circuit & Hardware Tinkering",
            "Hands-on Mechanical Design",
            "Planning & Spatial Design",
            "Lab Research & Bio-analysis",
        ],
        "input_type": "text",
        "placeholder": "Describe your strongest skills or select a chip...",
    },
    "COURSE_Q3_ACTIVITIES": {
        "question": "Do you enjoy programming, mathematics, electronics, designing, problem-solving or working with machines?",
        "suggestions": [
            "Programming & Problem-Solving",
            "Mathematics & Data Analysis",
            "Electronics & Embedded Systems",
            "Working with Machines",
            "Designing & Infrastructure",
            "Science & Lab Experiments",
        ],
        "input_type": "text",
        "placeholder": "Share what you enjoy doing most...",
    },
    "COURSE_Q4_FIELDS": {
        "question": "Which technical fields interest you?",
        "suggestions": [
            "Software, Web & Cloud",
            "AI, Machine Learning & Data Science",
            "Embedded Systems, VLSI & Robotics",
            "Power Systems & Electric Vehicles",
            "Automotive, Aerospace & Manufacturing",
            "Construction & Smart Cities",
            "Genetics, Healthcare & Biotech",
        ],
        "input_type": "text",
        "placeholder": "Enter technical areas that excite you...",
    },
    "COURSE_Q5_CAREERS": {
        "question": "What kind of career would you like to pursue?",
        "suggestions": [
            "Software / Full-Stack Engineer",
            "AI / ML / Data Scientist",
            "Core Electronics / Chip Design",
            "Electrical / Energy Engineer",
            "Mechanical / Robotics Engineer",
            "Civil / Structural Engineer",
            "Biotech / Pharma Researcher",
            "Not sure yet — help me explore",
        ],
        "input_type": "text",
        "placeholder": "Describe your career goal or choose 'Not sure yet'...",
    },
    "COURSE_Q6_LEARNING": {
        "question": "Do you prefer practical or theoretical learning?",
        "suggestions": [
            "Mostly Practical / Hands-on",
            "Balanced (Theory + Practical)",
            "Mostly Theoretical / Research",
        ],
        "input_type": "text",
        "placeholder": "Select your preferred learning style...",
    },
    "COLLEGE_PERMISSION": {
        "question": "Would you like to know whether you have a chance of getting admission into one of the Top 10 engineering colleges in Tamil Nadu?",
        "suggestions": [
            "Yes, check my eligibility.",
            "No, maybe later.",
        ],
        "input_type": "choice",
        "placeholder": "Choose Yes or No...",
    },
    "COLLEGE_CUTOFF": {
        "question": "What is your TNEA cutoff out of 200?",
        "suggestions": ["198.5", "194.0", "188.0", "178.0", "160.0"],
        "input_type": "number",
        "placeholder": "Enter your TNEA cutoff (0 to 200), e.g., 192.5",
    },
    "COLLEGE_LOCATION": {
        "question": "Would you prefer to study in Tamil Nadu?",
        "suggestions": ["Yes.", "No."],
        "input_type": "choice",
        "placeholder": "Choose Yes or No...",
    },
    "COLLEGE_BUDGET": {
        "question": "What is your approximate annual college budget?",
        "suggestions": [
            "Below ₹50,000",
            "₹50,000 – ₹1,00,000",
            "₹1,00,000 – ₹1,50,000",
            "₹1,50,000+",
        ],
        "input_type": "text",
        "placeholder": "Select a range or enter a custom annual amount in INR (e.g., 75000)...",
    },
}


@dataclass
class ChatSession:
    """In-memory state for a single CareerCompass user session."""

    session_id: str
    state: str = "COURSE_Q1_SUBJECTS"
    answers: Dict[str, Any] = field(default_factory=dict)
    step_history: List[str] = field(default_factory=list)
    editing_return_state: Optional[str] = None
    needs_followup: bool = False
    followup_config: Optional[Dict[str, Any]] = None
    course_result: Optional[Dict[str, Any]] = None
    college_result: Optional[Dict[str, Any]] = None


class ConversationManager:
    """Manages CareerCompass sessions, adaptive follow-ups, edits, and both engines."""

    def __init__(self) -> None:
        self._sessions: Dict[str, ChatSession] = {}

    def create_session(self) -> Dict[str, Any]:
        session_id = str(uuid.uuid4())
        session = ChatSession(session_id=session_id)
        self._sessions[session_id] = session
        return self._build_response(
            session=session,
            bot_messages=[
                "Welcome to CareerCompass! I will help you discover the best engineering courses for your strengths, and then check your admission outlook across the Top 10 Tamil Nadu engineering colleges.",
                self._format_question(session),
            ],
        )

    def get_session(self, session_id: str) -> Optional[ChatSession]:
        return self._sessions.get(session_id)

    def restart_session(self, session_id: Optional[str] = None) -> Dict[str, Any]:
        if session_id and session_id in self._sessions:
            del self._sessions[session_id]
        return self.create_session()

    def handle_message(self, session_id: str, user_message: str) -> Dict[str, Any]:
        session = self._sessions.get(session_id)
        if not session:
            session = ChatSession(session_id=session_id)
            self._sessions[session_id] = session

        raw = (user_message or "").strip()
        lower = raw.lower()

        # Global commands: restart or edit/go back
        if lower in ("restart", "start over", "reset", "new assessment"):
            return self.restart_session(session_id)

        edit_request = self._detect_edit_command(lower, session)
        if edit_request is not None:
            return edit_request

        if session.state == "COMPLETE":
            return self._handle_post_completion_message(session, raw)

        return self._process_current_state(session, raw)

    def edit_answer(self, session_id: str, step_id: str, new_value: str) -> Dict[str, Any]:
        """Directly update a previously answered step and recompute downstream results."""
        session = self._sessions.get(session_id)
        if not session:
            return self.create_session()

        if step_id not in STEP_TO_FIELD:
            return self._build_response(
                session=session,
                bot_messages=["I could not find that question to edit. You can continue from here or click Restart Assessment."],
                validation_error="Unknown step.",
            )

        valid_resp = self._validate_for_step(step_id, new_value)
        if not valid_resp["ok"]:
            return self._build_response(
                session=session,
                bot_messages=[valid_resp["error"]],
                validation_error=valid_resp["error"],
            )

        field_name = STEP_TO_FIELD[step_id]
        session.answers[field_name] = valid_resp["parsed"]

        if step_id == "COLLEGE_PERMISSION":
            if valid_resp["parsed"] is False:
                session.college_result = None
                session.state = "COMPLETE"
                return self._build_response(
                    session=session,
                    bot_messages=[
                        "Updated your preference! Skipping the college eligibility check and keeping your Top 3 course recommendations ready."
                    ],
                )
            session.state = "COLLEGE_CUTOFF"
            return self._build_response(
                session=session,
                bot_messages=["Updated! Let's check your Top 10 Tamil Nadu college eligibility.", self._format_question(session)],
            )

        if step_id == "COLLEGE_LOCATION" and valid_resp["parsed"] is False:
            session.college_result = None
            session.state = "COMPLETE"
            return self._build_response(
                session=session,
                bot_messages=[
                    "Updated! Currently, CareerCompass's college engine covers only the selected Top 10 engineering colleges in Tamil Nadu via TNEA counselling. Your Top 3 course recommendations remain active below."
                ],
            )

        # Recompute Engine 1 if course answers already exist
        if self._has_all_engine1_answers(session):
            session.course_result = recommend_courses(self._engine1_answer_dict(session))

        # Recompute Engine 2 if college inputs are present and student wanted TN colleges
        if (
            session.answers.get("wants_college_check") is True
            and session.answers.get("prefer_tamil_nadu") is True
            and "tnea_cutoff" in session.answers
            and "budget" in session.answers
            and session.course_result is not None
        ):
            budget_obj = session.answers["budget"]
            session.college_result = match_top_10_colleges(
                student_cutoff=session.answers["tnea_cutoff"],
                preferred_courses=session.course_result["top_courses"],
                max_annual_budget=budget_obj["max_annual_inr"],
                budget_label=budget_obj["label"],
            )

        bot_msgs = [f"Updated **{STEP_LABELS.get(step_id, step_id)}** and refreshed your recommendations!"]
        if session.state != "COMPLETE":
            bot_msgs.append(self._format_question(session))

        return self._build_response(session=session, bot_messages=bot_msgs)

    def _process_current_state(self, session: ChatSession, raw: str) -> Dict[str, Any]:
        step = session.state
        validation = self._validate_for_step(step, raw)
        if not validation["ok"]:
            return self._build_response(
                session=session,
                bot_messages=[validation["error"]],
                validation_error=validation["error"],
            )

        field_name = STEP_TO_FIELD[step]
        session.answers[field_name] = validation["parsed"]
        if step not in session.step_history:
            session.step_history.append(step)

        # If we were editing an earlier question via chat, return/recompute cleanly
        if session.editing_return_state:
            target = session.editing_return_state
            session.editing_return_state = None
            if self._has_all_engine1_answers(session):
                session.course_result = recommend_courses(self._engine1_answer_dict(session))
            if (
                target == "COMPLETE"
                and session.answers.get("wants_college_check")
                and session.answers.get("prefer_tamil_nadu")
                and "tnea_cutoff" in session.answers
                and "budget" in session.answers
            ):
                b = session.answers["budget"]
                session.college_result = match_top_10_colleges(
                    student_cutoff=session.answers["tnea_cutoff"],
                    preferred_courses=session.course_result["top_courses"],
                    max_annual_budget=b["max_annual_inr"],
                    budget_label=b["label"],
                )
            session.state = target
            msgs = [f"Got it — I've updated your {STEP_LABELS.get(step, 'answer')}."]
            if target != "COMPLETE":
                msgs.append(self._format_question(session))
            return self._build_response(session=session, bot_messages=msgs)

        # Normal state transitions
        if step in ("COURSE_Q1_SUBJECTS", "COURSE_Q2_SKILLS", "COURSE_Q3_ACTIVITIES", "COURSE_Q4_FIELDS", "COURSE_Q5_CAREERS"):
            next_idx = ENGINE1_STEPS.index(step) + 1
            session.state = ENGINE1_STEPS[next_idx]
            ack = self._build_acknowledgement(step, validation["parsed"], session)
            return self._build_response(
                session=session,
                bot_messages=[f"{ack} {self._format_question(session)}".strip()],
            )

        if step == "COURSE_Q6_LEARNING":
            # Check whether an adaptive follow-up question adds real clarity without being repetitive
            followup = self._maybe_build_followup(session)
            if followup is not None:
                session.needs_followup = True
                session.followup_config = followup
                session.state = "COURSE_FOLLOWUP"
                return self._build_response(
                    session=session,
                    bot_messages=[followup["intro"], followup["question"]],
                )
            return self._finalize_engine1(session)

        if step == "COURSE_FOLLOWUP":
            return self._finalize_engine1(session)

        if step == "COLLEGE_PERMISSION":
            if validation["parsed"] is False:
                session.college_result = None
                session.state = "COMPLETE"
                return self._build_response(
                    session=session,
                    bot_messages=[
                        "No problem! We'll skip the Tamil Nadu college check for now. Here is your Course Recommendation Summary—you can click 'Restart Assessment' anytime or tell me 'check colleges' if you change your mind."
                    ],
                )
            session.state = "COLLEGE_CUTOFF"
            return self._build_response(
                session=session,
                bot_messages=[f"Great, let's check your chances across the Top 10 Tamil Nadu colleges! {self._format_question(session)}"],
            )

        if step == "COLLEGE_CUTOFF":
            session.state = "COLLEGE_LOCATION"
            cutoff = validation["parsed"]
            return self._build_response(
                session=session,
                bot_messages=[f"Recorded your TNEA cutoff as {cutoff}/200. {self._format_question(session)}"],
            )

        if step == "COLLEGE_LOCATION":
            if validation["parsed"] is False:
                session.college_result = None
                session.state = "COMPLETE"
                return self._build_response(
                    session=session,
                    bot_messages=[
                        "Thank you for sharing! This college recommendation engine currently covers only the selected Top 10 engineering colleges in Tamil Nadu through TNEA counselling. You can continue exploring your Top 3 recommended engineering courses above, or restart anytime."
                    ],
                )
            session.state = "COLLEGE_BUDGET"
            return self._build_response(
                session=session,
                bot_messages=[f"Got it — focusing on Tamil Nadu colleges. {self._format_question(session)}"],
            )

        if step == "COLLEGE_BUDGET":
            budget_obj = validation["parsed"]
            session.college_result = match_top_10_colleges(
                student_cutoff=session.answers["tnea_cutoff"],
                preferred_courses=session.course_result["top_courses"],
                max_annual_budget=budget_obj["max_annual_inr"],
                budget_label=budget_obj["label"],
            )
            session.state = "COMPLETE"
            count = session.college_result["matched_count"]
            if count > 0:
                msg = (
                    f"Based on your TNEA cutoff of {session.answers['tnea_cutoff']}/200, your recommended courses, "
                    f"and your budget ({budget_obj['label']}), I found {count} matching institution(s) among the Top 10 Tamil Nadu colleges. "
                    "Remember that Reach / Target / Safer are reference estimates against TNEA 2024 OC cutoffs, not admission guarantees."
                )
            else:
                msg = session.college_result["no_match_explanation"]
            return self._build_response(session=session, bot_messages=[msg])

        return self._build_response(session=session, bot_messages=["How would you like to proceed?"])

    def _finalize_engine1(self, session: ChatSession) -> Dict[str, Any]:
        session.course_result = recommend_courses(self._engine1_answer_dict(session))
        session.state = "COLLEGE_PERMISSION"
        top_names = ", ".join(c["short_name"] for c in session.course_result["top_courses"])
        summary_intro = (
            f"I've analyzed your subjects, skills, interests, and learning preference! "
            f"Your Top 3 recommended engineering courses are {top_names}. "
            f"Review your compatibility cards below."
        )
        return self._build_response(
            session=session,
            bot_messages=[summary_intro, self._format_question(session)],
        )

    def _maybe_build_followup(self, session: ChatSession) -> Optional[Dict[str, Any]]:
        """Ask a non-repetitive follow-up question if the student's responses are uncertain or closely tied."""
        careers_ans = str(session.answers.get("careers", ""))
        fields_ans = str(session.answers.get("fields", ""))
        prelim = recommend_courses(self._engine1_answer_dict(session))
        top2 = prelim["top_courses"][:2]
        close_tie = len(top2) == 2 and (top2[0]["compatibility_percentage"] - top2[1]["compatibility_percentage"]) <= 3

        if is_unsure_response(careers_ans) or is_unsure_response(fields_ans):
            return {
                "intro": "Since you're still exploring your career path, one quick follow-up will help sharpen your match.",
                "question": "If you had to pick one kind of project to spend a semester building, which sounds most exciting?",
                "suggestions": [
                    "Building apps, websites, or software systems",
                    "Training AI models & analyzing patterns in data",
                    "Designing circuits, microchips, or smart hardware",
                    "Building mechanical machines, vehicles, or structures",
                ],
                "input_type": "text",
                "placeholder": "Pick a project style or describe your own...",
            }

        if close_tie:
            c1, c2 = top2[0]["short_name"], top2[1]["short_name"]
            return {
                "intro": f"Your profile shows a very close match between {c1} and {c2}.",
                "question": f"To break the tie between {c1} and {c2}, which appeals to you more in your day-to-day work?",
                "suggestions": [
                    f"Focus deeper on {c1} core concepts",
                    f"Lean toward {c2} applications",
                    "I like both equally — keep both in my top picks",
                ],
                "input_type": "text",
                "placeholder": "Share your preference to refine the ranking...",
            }

        return None

    def _build_acknowledgement(self, step: str, answer: str, session: ChatSession) -> str:
        if step == "COURSE_Q1_SUBJECTS":
            return f"{answer} gives you a great foundation."
        if step == "COURSE_Q2_SKILLS":
            return f"Nice—{answer} is a valuable engineering strength."
        if step == "COURSE_Q3_ACTIVITIES":
            return "Got it!"
        if step == "COURSE_Q4_FIELDS":
            return f"Exploring {answer} opens up exciting engineering tracks."
        if step == "COURSE_Q5_CAREERS":
            if is_unsure_response(answer):
                return "It's completely fine to be unsure right now—we'll use your interests and strengths to guide you."
            return f"Aiming for {answer} gives us a clear direction."
        return ""

    def _format_question(self, session: ChatSession) -> str:
        step = session.state
        if step == "COURSE_FOLLOWUP" and session.followup_config:
            return session.followup_config["question"]

        if step == "COURSE_Q3_ACTIVITIES":
            # Avoid sounding repetitive if student already named programming/math/electronics in Q1/Q2
            prior = f"{session.answers.get('subjects', '')} {session.answers.get('skills', '')}".lower()
            if "programming" in prior or "coding" in prior:
                return "Beyond coding, do you enjoy mathematics, electronics, designing, problem-solving, or working with machines?"
            if "electronics" in prior or "circuit" in prior:
                return "Alongside electronics, do you also enjoy programming, mathematics, designing, problem-solving, or working with machines?"

        return QUESTION_CONFIG[step]["question"]

    def _validate_for_step(self, step: str, raw: str) -> Dict[str, Any]:
        if step in ("COLLEGE_PERMISSION", "COLLEGE_LOCATION"):
            res = validate_yes_no(raw)
            return {"ok": res.is_valid, "parsed": res.value, "error": res.error}
        if step == "COLLEGE_CUTOFF":
            res = validate_tnea_cutoff(raw)
            return {"ok": res.is_valid, "parsed": res.value, "error": res.error}
        if step == "COLLEGE_BUDGET":
            res = validate_budget_input(raw)
            return {"ok": res.is_valid, "parsed": res.value, "error": res.error}
        res = validate_text_response(raw)
        return {"ok": res.is_valid, "parsed": res.value, "error": res.error}

    def _detect_edit_command(self, lower: str, session: ChatSession) -> Optional[Dict[str, Any]]:
        if lower in ("go back", "back", "previous", "previous question") and session.step_history:
            prev_step = session.step_history.pop()
            session.editing_return_state = session.state if session.state != prev_step else None
            session.state = prev_step
            return self._build_response(
                session=session,
                bot_messages=[f"Sure! Let's revisit **{STEP_LABELS.get(prev_step, prev_step)}**.", self._format_question(session)],
            )

        edit_match = re.search(r"\b(?:change|edit|correct|update)\b.*\b(1|2|3|4|5|6|subject|subjects|skill|skills|activity|activities|field|fields|career|learning|cutoff|budget|location)\b", lower)
        if edit_match:
            token = edit_match.group(1)
            token_map = {
                "1": "COURSE_Q1_SUBJECTS",
                "subject": "COURSE_Q1_SUBJECTS",
                "subjects": "COURSE_Q1_SUBJECTS",
                "2": "COURSE_Q2_SKILLS",
                "skill": "COURSE_Q2_SKILLS",
                "skills": "COURSE_Q2_SKILLS",
                "3": "COURSE_Q3_ACTIVITIES",
                "activity": "COURSE_Q3_ACTIVITIES",
                "activities": "COURSE_Q3_ACTIVITIES",
                "4": "COURSE_Q4_FIELDS",
                "field": "COURSE_Q4_FIELDS",
                "fields": "COURSE_Q4_FIELDS",
                "5": "COURSE_Q5_CAREERS",
                "career": "COURSE_Q5_CAREERS",
                "6": "COURSE_Q6_LEARNING",
                "learning": "COURSE_Q6_LEARNING",
                "cutoff": "COLLEGE_CUTOFF",
                "budget": "COLLEGE_BUDGET",
                "location": "COLLEGE_LOCATION",
            }
            target_step = token_map.get(token)
            if target_step:
                session.editing_return_state = session.state
                session.state = target_step
                return self._build_response(
                    session=session,
                    bot_messages=[f"No problem! Let's update **{STEP_LABELS[target_step]}**.", self._format_question(session)],
                )
        return None

    def _handle_post_completion_message(self, session: ChatSession, raw: str) -> Dict[str, Any]:
        lower = raw.lower()
        if "check college" in lower or "tamil nadu" in lower or "eligibility" in lower:
            session.answers["wants_college_check"] = True
            session.state = "COLLEGE_CUTOFF"
            return self._build_response(
                session=session,
                bot_messages=["Sure! Let's check your Top 10 Tamil Nadu college eligibility.", self._format_question(session)],
            )
        return self._build_response(
            session=session,
            bot_messages=[
                "Your CareerCompass assessment is complete! You can edit any previous answer on the left panel, ask to 'change cutoff' or 'change budget', or click Restart Assessment to start fresh."
            ],
        )

    def _has_all_engine1_answers(self, session: ChatSession) -> bool:
        return all(
            k in session.answers
            for k in ("subjects", "skills", "activities", "fields", "careers", "learning_style")
        )

    def _engine1_answer_dict(self, session: ChatSession) -> Dict[str, str]:
        return {
            "subjects": str(session.answers.get("subjects", "")),
            "skills": str(session.answers.get("skills", "")),
            "activities": str(session.answers.get("activities", "")),
            "fields": str(session.answers.get("fields", "")),
            "careers": str(session.answers.get("careers", "")),
            "learning_style": str(session.answers.get("learning_style", "")),
            "followup": str(session.answers.get("followup", "")),
        }

    def _compute_progress(self, session: ChatSession) -> Dict[str, Any]:
        if session.state.startswith("COURSE_"):
            total = 7 if session.needs_followup else 6
            step_index_map = {
                "COURSE_Q1_SUBJECTS": 1,
                "COURSE_Q2_SKILLS": 2,
                "COURSE_Q3_ACTIVITIES": 3,
                "COURSE_Q4_FIELDS": 4,
                "COURSE_Q5_CAREERS": 5,
                "COURSE_Q6_LEARNING": 6,
                "COURSE_FOLLOWUP": 7,
            }
            cur = step_index_map.get(session.state, 1)
            pct = round(((cur - 1) / total) * 60)
            return {
                "phase": "Engine 1: Course Discovery",
                "current_step": cur,
                "total_steps": total,
                "percentage": pct,
                "label": f"Course Discovery • Step {cur} of {total}",
            }

        if session.state.startswith("COLLEGE_"):
            col_map = {
                "COLLEGE_PERMISSION": 1,
                "COLLEGE_CUTOFF": 2,
                "COLLEGE_LOCATION": 3,
                "COLLEGE_BUDGET": 4,
            }
            cur = col_map.get(session.state, 1)
            pct = 60 + round(((cur - 1) / 4) * 40)
            return {
                "phase": "Engine 2: Top 10 TN College Matching",
                "current_step": cur,
                "total_steps": 4,
                "percentage": pct,
                "label": f"College Eligibility • Step {cur} of 4",
            }

        return {
            "phase": "Complete",
            "current_step": 1,
            "total_steps": 1,
            "percentage": 100,
            "label": "Assessment Complete • 100%",
        }

    def _current_suggestions(self, session: ChatSession) -> List[str]:
        if session.state == "COMPLETE":
            if session.college_result is None:
                return ["Check Top 10 TN College Eligibility", "Restart Assessment"]
            return ["Restart Assessment"]
        if session.state == "COURSE_FOLLOWUP" and session.followup_config:
            return session.followup_config["suggestions"]
        cfg = QUESTION_CONFIG.get(session.state)
        return cfg["suggestions"] if cfg else []

    def _current_input_meta(self, session: ChatSession) -> Dict[str, Any]:
        if session.state == "COMPLETE":
            return {"input_type": "text", "placeholder": "Ask to edit an answer (e.g. 'change cutoff') or restart..."}
        if session.state == "COURSE_FOLLOWUP" and session.followup_config:
            return {
                "input_type": session.followup_config["input_type"],
                "placeholder": session.followup_config["placeholder"],
            }
        cfg = QUESTION_CONFIG.get(session.state, {})
        return {
            "input_type": cfg.get("input_type", "text"),
            "placeholder": cfg.get("placeholder", "Type your answer..."),
        }

    def _recorded_answers_list(self, session: ChatSession) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        ordered_steps = [
            "COURSE_Q1_SUBJECTS",
            "COURSE_Q2_SKILLS",
            "COURSE_Q3_ACTIVITIES",
            "COURSE_Q4_FIELDS",
            "COURSE_Q5_CAREERS",
            "COURSE_Q6_LEARNING",
            "COURSE_FOLLOWUP",
            "COLLEGE_PERMISSION",
            "COLLEGE_CUTOFF",
            "COLLEGE_LOCATION",
            "COLLEGE_BUDGET",
        ]
        for st in ordered_steps:
            fld = STEP_TO_FIELD[st]
            if fld in session.answers:
                val = session.answers[fld]
                if isinstance(val, bool):
                    display_val = "Yes" if val else "No"
                elif isinstance(val, dict) and "label" in val:
                    display_val = val["label"]
                else:
                    display_val = str(val)
                items.append(
                    {
                        "step_id": st,
                        "label": STEP_LABELS[st],
                        "value": display_val,
                    }
                )
        return items

    def _build_response(
        self,
        session: ChatSession,
        bot_messages: List[str],
        validation_error: Optional[str] = None,
    ) -> Dict[str, Any]:
        input_meta = self._current_input_meta(session)
        return {
            "session_id": session.session_id,
            "state": session.state,
            "bot_messages": bot_messages,
            "suggestions": self._current_suggestions(session),
            "input_type": input_meta["input_type"],
            "placeholder": input_meta["placeholder"],
            "progress": self._compute_progress(session),
            "recorded_answers": self._recorded_answers_list(session),
            "course_recommendations": session.course_result,
            "college_recommendations": session.college_result,
            "validation_error": validation_error,
        }
