"""FastAPI application for CareerCompass."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.college_matcher import load_colleges
from backend.conversation_manager import ConversationManager
from backend.course_recommender import load_courses


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="CareerCompass API",
    description="Intelligent Course & Top 10 Tamil Nadu College Recommendation Chatbot",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

manager = ConversationManager()


class ChatMessageRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=0)


class EditAnswerRequest(BaseModel):
    session_id: str = Field(..., min_length=1)
    step_id: str = Field(..., min_length=1)
    new_value: str = Field(..., min_length=1)


class RestartRequest(BaseModel):
    session_id: Optional[str] = None


@app.get("/api/health")
def health_check() -> dict:
    return {"status": "ok", "app": "CareerCompass"}


@app.get("/api/metadata")
def get_metadata() -> dict:
    courses = load_courses()
    colleges_data = load_colleges()
    return {
        "courses_count": len(courses),
        "colleges_count": len(colleges_data["colleges"]),
        "colleges_metadata": colleges_data["metadata"],
    }


@app.post("/api/chat/start")
def start_chat() -> dict:
    return manager.create_session()


@app.post("/api/chat/message")
def send_chat_message(payload: ChatMessageRequest) -> dict:
    return manager.handle_message(payload.session_id, payload.message)


@app.post("/api/chat/edit")
def edit_chat_answer(payload: EditAnswerRequest) -> dict:
    return manager.edit_answer(payload.session_id, payload.step_id, payload.new_value)


@app.post("/api/chat/restart")
def restart_chat(payload: Optional[RestartRequest] = None) -> dict:
    sid = payload.session_id if payload else None
    return manager.restart_session(sid)


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_frontend():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return {"message": "CareerCompass API is running."}
