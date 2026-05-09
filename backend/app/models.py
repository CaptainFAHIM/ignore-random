from datetime import datetime, timezone

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CandidateProfile(BaseModel):
    desired_role: str
    experience_level: str = Field(default="mid")
    current_skills: list[str] = Field(default_factory=list)
    target_skills: list[str] = Field(default_factory=list)
    industry: str | None = None
    interview_focus: str | None = None


class InterviewQuestion(BaseModel):
    id: str
    question: str
    competency: str
    ideal_answer_signals: list[str] = Field(default_factory=list)


class InterviewAnswer(BaseModel):
    question_id: str
    answer: str


class SkillGap(BaseModel):
    skill: str
    reason: str
    priority: int = Field(default=3, ge=1, le=5)


class CourseRecommendation(BaseModel):
    title: str
    provider: str
    url: str | None = None
    description: str
    relevance: str
    difficulty: str | None = None
    estimated_duration_hours: int | None = None
    priority: int = Field(default=3, ge=1, le=5)


class InterviewSessionCreateRequest(BaseModel):
    candidate_profile: CandidateProfile
    question_count: int = Field(default=5, ge=3, le=10)


class InterviewSessionState(BaseModel):
    session_id: str
    candidate_profile: CandidateProfile
    questions: list[InterviewQuestion]
    answers: list[InterviewAnswer] = Field(default_factory=list)
    source: str
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class SubmitInterviewRequest(BaseModel):
    answers: list[InterviewAnswer]
    interviewer_notes: str | None = None


class InterviewEvaluation(BaseModel):
    score: int = Field(default=0, ge=0, le=100)
    summary: str
    strengths: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    skill_gaps: list[SkillGap] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    recommended_topics: list[str] = Field(default_factory=list)


class InterviewEvaluationResponse(BaseModel):
    session_id: str
    candidate_profile: CandidateProfile
    evaluation: InterviewEvaluation
    recommended_courses: list[CourseRecommendation]
    source: str
    generated_at: datetime = Field(default_factory=utc_now)


class CourseRecommendationRequest(BaseModel):
    candidate_profile: CandidateProfile
    skill_gaps: list[str] = Field(default_factory=list)
    recommended_topics: list[str] = Field(default_factory=list)
    max_courses: int = Field(default=5, ge=1, le=10)


class CourseRecommendationResponse(BaseModel):
    candidate_profile: CandidateProfile
    recommended_courses: list[CourseRecommendation]
    matched_topics: list[str] = Field(default_factory=list)
    source: str
    generated_at: datetime = Field(default_factory=utc_now)


class InterviewSessionResponse(BaseModel):
    session_id: str
    candidate_profile: CandidateProfile
    questions: list[InterviewQuestion]
    source: str
    created_at: datetime
