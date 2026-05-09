from __future__ import annotations

from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .models import (
    CourseRecommendationRequest,
    CourseRecommendationResponse,
    InterviewEvaluationResponse,
    InterviewSessionCreateRequest,
    InterviewSessionResponse,
    InterviewSessionState,
    SubmitInterviewRequest,
    utc_now,
)
from .services.llm import evaluate_interview, generate_interview_questions
from .services.recommendations import recommend_courses

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

INTERVIEW_SESSIONS: dict[str, InterviewSessionState] = {}


@app.get("/health")
def health() -> dict[str, object]:
    return {
        "status": "ok",
        "openai_enabled": bool(settings.openai_api_key),
        "model": settings.openai_model,
    }


@app.post(f"{settings.api_prefix}/interviews", response_model=InterviewSessionResponse)
def create_interview_session(request: InterviewSessionCreateRequest) -> InterviewSessionResponse:
    session_id = str(uuid4())
    questions, source = generate_interview_questions(request.candidate_profile, request.question_count)
    session = InterviewSessionState(
        session_id=session_id,
        candidate_profile=request.candidate_profile,
        questions=questions,
        source=source,
    )
    INTERVIEW_SESSIONS[session_id] = session
    return InterviewSessionResponse(
        session_id=session_id,
        candidate_profile=session.candidate_profile,
        questions=session.questions,
        source=session.source,
        created_at=session.created_at,
    )


@app.get(f"{settings.api_prefix}/interviews/{{session_id}}", response_model=InterviewSessionState)
def get_interview_session(session_id: str) -> InterviewSessionState:
    session = INTERVIEW_SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Interview session not found.")
    return session


@app.post(f"{settings.api_prefix}/interviews/{{session_id}}/submit", response_model=InterviewEvaluationResponse)
def submit_interview_answers(session_id: str, request: SubmitInterviewRequest) -> InterviewEvaluationResponse:
    session = INTERVIEW_SESSIONS.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Interview session not found.")

    evaluation, source = evaluate_interview(
        profile=session.candidate_profile,
        questions=session.questions,
        answers=request.answers,
        interviewer_notes=request.interviewer_notes,
    )

    recommendation_request = CourseRecommendationRequest(
        candidate_profile=session.candidate_profile,
        skill_gaps=[skill_gap.skill for skill_gap in evaluation.skill_gaps],
        recommended_topics=evaluation.recommended_topics,
        max_courses=5,
    )
    recommended_courses, _ = recommend_courses(recommendation_request)

    session.answers = request.answers
    session.updated_at = utc_now()
    session.source = source
    INTERVIEW_SESSIONS[session_id] = session

    return InterviewEvaluationResponse(
        session_id=session_id,
        candidate_profile=session.candidate_profile,
        evaluation=evaluation,
        recommended_courses=recommended_courses,
        source=source,
    )


@app.post(f"{settings.api_prefix}/recommendations/courses", response_model=CourseRecommendationResponse)
def course_recommendations(request: CourseRecommendationRequest) -> CourseRecommendationResponse:
    recommended_courses, matched_topics = recommend_courses(request)
    return CourseRecommendationResponse(
        candidate_profile=request.candidate_profile,
        recommended_courses=recommended_courses,
        matched_topics=matched_topics,
        source="catalog-match",
    )
