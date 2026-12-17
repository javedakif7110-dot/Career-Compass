"MY FIRST AI CHATBOT !!" 🥳
# CareerCompass – Intelligent Course & Top 10 College Recommendation Chatbot

CareerCompass is a full-stack interactive career counselling web application built with **HTML5**, **CSS3**, **JavaScript**, and **Python FastAPI**.

## Features

- **Engine 1: Course Recommendation**
  - Interactive one-question-at-a-time profiling across 6 core dimensions (subjects, skills, activities, technical fields, career goals, learning style) plus adaptive non-repetitive follow-ups.
  - Weighted compatibility scoring across 9 engineering disciplines (`data/courses.json`).
  - Explains *why* each of the Top 3 courses fits the student, matched interests/skills, and career paths.
- **Engine 2: Top 10 Tamil Nadu College Recommendation**
  - Evaluates eligibility strictly against 10 selected premier Tamil Nadu engineering colleges (`data/colleges.json`) using TNEA 2024 Open Competition (OC) closing cutoffs, course availability, and tuition affordability.
  - Classifies matching colleges into **Safer**, **Target**, and **Reach** estimates (never fabricating predictions or adding unverified colleges).
- **Interactive Chatbot UX**
  - Modern blue-and-white split layout with chat bubbles, quick-reply chips, typing indicator, live progress bar, editable answer summary, and Restart Assessment button.

## Project Structure

```
CareerCompass/
├── backend/
│   ├── main.py                  # FastAPI application & API endpoints
│   ├── conversation_manager.py  # Session state machine & adaptive dialogue
│   ├── course_recommender.py    # Engine 1: profile analysis & weighted scoring
│   ├── college_matcher.py       # Engine 2: Top 10 TN TNEA college matching
│   └── validators.py            # Input validation (cutoff, budget, yes/no, text)
├── data/
│   ├── courses.json             # 9 engineering courses & dimension weights
│   └── colleges.json            # Exactly 10 verified TN colleges (TNEA 2024 OC)
├── frontend/
│   ├── index.html               # Semantic HTML5 UI
│   ├── styles.css               # Blue-and-white responsive design
│   └── app.js                   # Interactive client logic
├── tests/
│   ├── test_engine1.py
│   ├── test_engine2.py
│   └── test_chatbot_scenarios.py
└── requirements.txt
```

## Run Locally

```bash
uvicorn backend.main:app --reload --port 8000
```

Then open http://127.0.0.1:8000 in your browser.

## Run Tests

```bash
python -m pytest -v
```
