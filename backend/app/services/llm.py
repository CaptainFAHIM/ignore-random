from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any

from ..config import get_settings
from ..models import CandidateProfile, InterviewAnswer, InterviewEvaluation, InterviewQuestion, SkillGap

logger = logging.getLogger(__name__)

try:
    from openai import OpenAI
except Exception:  # pragma: no cover - optional dependency during local development
    OpenAI = None


def _clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.lower()).strip()


def _extract_json_payload(content: str) -> dict[str, Any]:
    try:
        payload = json.loads(content)
        return payload if isinstance(payload, dict) else {"result": payload}
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if match:
            payload = json.loads(match.group(0))
            return payload if isinstance(payload, dict) else {"result": payload}
        raise


@lru_cache(maxsize=1)
def _get_client() -> Any | None:
    settings = get_settings()
    if not settings.openai_api_key or OpenAI is None:
        return None
    return OpenAI(api_key=settings.openai_api_key)


def _call_openai_json(system_prompt: str, user_prompt: str, fallback_payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    settings = get_settings()
    client = _get_client()

    if client is None:
        return fallback_payload, False

    try:
        response = client.chat.completions.create(
            model=settings.openai_model,
            temperature=0.2,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        )
        content = response.choices[0].message.content or "{}"
        return _extract_json_payload(content), True
    except Exception:
        logger.exception("OpenAI request failed; falling back to deterministic output.")
        return fallback_payload, False


def _role_prompt_chunks(profile: CandidateProfile) -> list[str]:
    role = profile.desired_role.lower()
    chunks = [profile.desired_role]
    if profile.interview_focus:
        chunks.append(profile.interview_focus)
    if "frontend" in role:
        chunks.extend(["JavaScript", "React", "UI architecture", "state management"])
    elif "backend" in role or "api" in role:
        chunks.extend(["FastAPI", "APIs", "databases", "auth", "system design"])
    elif "data" in role or "analyst" in role:
        chunks.extend(["SQL", "data modeling", "analytics", "experimentation"])
    elif "machine" in role or "ml" in role or "ai" in role:
        chunks.extend(["modeling", "evaluation", "python", "LLMs"])
    else:
        chunks.extend(profile.target_skills[:4])
    return chunks


def _fallback_questions(profile: CandidateProfile, question_count: int) -> list[dict[str, Any]]:
    role = profile.desired_role.lower()
    prompt_chunks = _role_prompt_chunks(profile)

    template_map = {
        "frontend": [
            ("frontend fundamentals", "How do you structure a React application for maintainability?", ["component design", "state management", "clean architecture"]),
            ("ui performance", "How would you diagnose and reduce a slow rendering UI?", ["profiling", "memoization", "render behavior"]),
            ("api integration", "How do you manage loading, empty, and error states when calling APIs?", ["async state", "resilience", "good UX"]),
            ("testing", "What is your approach to testing frontend components and user flows?", ["unit testing", "integration testing", "confidence"]),
            ("collaboration", "Tell me about a time you handled conflicting product and design feedback.", ["communication", "tradeoffs", "stakeholder management"]),
        ],
        "backend": [
            ("api design", "How would you design a versioned REST API for a course recommendation service?", ["resource design", "validation", "versioning"]),
            ("data modeling", "How would you model interview sessions, answers, and recommendations in a database?", ["relational modeling", "indexes", "integrity"]),
            ("scalability", "What would you change if the recommendation endpoint became slow under load?", ["caching", "queues", "performance"]),
            ("security", "How would you secure an API that stores candidate interview data?", ["auth", "least privilege", "data privacy"]),
            ("observability", "What logs and metrics would you add for debugging API failures?", ["structured logging", "metrics", "tracing"]),
        ],
        "data": [
            ("sql", "How would you analyze the performance of candidates across interview sessions using SQL?", ["joins", "grouping", "aggregation"]),
            ("experimentation", "How do you decide whether an interview rubric is working?", ["metrics", "evaluation", "analysis"]),
            ("data modeling", "How would you design a schema for storing interview transcripts?", ["normalization", "relationships", "quality"]),
            ("analytics", "How would you turn interview feedback into actionable learning recommendations?", ["insights", "ranking", "business value"]),
            ("communication", "Explain a difficult analysis to a non-technical stakeholder.", ["clarity", "storytelling", "impact"]),
        ],
    }

    selected_templates: list[tuple[str, str, list[str]]] = []
    for key, questions in template_map.items():
        if key in role:
            selected_templates = questions
            break

    if not selected_templates:
        selected_templates = [
            ("problem solving", "Walk me through how you approach a complex problem from first principles.", ["structured thinking", "clarity", "tradeoffs"]),
            ("domain depth", "Which technical area do you want to deepen over the next 90 days, and why?", ["self-awareness", "planning", "motivation"]),
            ("communication", "Describe a time you had to explain a technical idea to a non-technical audience.", ["communication", "adaptation", "simplicity"]),
            ("quality", "How do you validate your work before handing it off?", ["testing", "review", "confidence"]),
            ("growth", "What feedback have you acted on recently, and what changed afterward?", ["growth mindset", "coaching", "improvement"]),
        ]

    questions: list[dict[str, Any]] = []
    for index in range(question_count):
        competency, question_text, signals = selected_templates[index % len(selected_templates)]
        questions.append(
            {
                "id": f"q{index + 1}",
                "question": question_text,
                "competency": competency,
                "ideal_answer_signals": signals + prompt_chunks[:2],
            }
        )
    return questions


def _fallback_evaluation(
    profile: CandidateProfile,
    questions: list[InterviewQuestion],
    answers: list[InterviewAnswer],
    interviewer_notes: str | None,
) -> InterviewEvaluation:
    answer_lookup = {answer.question_id: answer.answer for answer in answers}
    answered_count = len([answer for answer in answers if answer.answer.strip()])
    total_questions = max(len(questions), 1)
    coverage = answered_count / total_questions

    notes = interviewer_notes or ""
    strengths: list[str] = []
    gaps: list[str] = []
    skill_gaps: list[SkillGap] = []
    recommended_topics: list[str] = []

    combined_text = _clean_text(" ".join(answer_lookup.values()) + " " + notes)

    for skill in profile.current_skills:
        if len(skill) > 2 and skill.lower() in combined_text:
            strengths.append(f"Demonstrated experience with {skill}.")

    for target_skill in profile.target_skills:
        normalized_target = _clean_text(target_skill)
        if normalized_target not in combined_text:
            skill_gaps.append(
                SkillGap(
                    skill=target_skill,
                    reason=f"The interview answers did not clearly demonstrate {target_skill}.",
                    priority=4,
                )
            )
            recommended_topics.append(target_skill)

    if not strengths:
        strengths.append("Provided a baseline answer structure that can be expanded with examples and metrics.")

    if not skill_gaps:
        fallback_topic = profile.interview_focus or profile.desired_role
        skill_gaps.append(
            SkillGap(
                skill=fallback_topic,
                reason="The profile did not surface an obvious hard-skill gap, so the recommendation is focused on role readiness.",
                priority=3,
            )
        )
        recommended_topics.append(fallback_topic)

    for question in questions:
        answer = answer_lookup.get(question.id, "").strip()
        if not answer:
            gaps.append(f"No answer was provided for: {question.question}")
        elif len(answer.split()) < 25:
            gaps.append(f"The answer for '{question.competency}' could use more detail and concrete examples.")

    score = 45 + int(coverage * 30) + min(len(strengths) * 5, 15) - min(len(gaps) * 2, 15)
    score = max(0, min(score, 100))

    summary = (
        f"The candidate showed a {profile.experience_level} level response pattern for {profile.desired_role}. "
        f"Strengths were more visible in the answered questions, while the main growth areas were {', '.join([gap.skill for gap in skill_gaps[:3]])}."
    )

    next_steps = [
        f"Review the top gap areas: {', '.join([gap.skill for gap in skill_gaps[:3]])}.",
        "Practice one scenario-based response and one follow-up question for each weak area.",
        "Re-run the interview after targeted study to measure progress.",
    ]

    return InterviewEvaluation(
        score=score,
        summary=summary,
        strengths=strengths,
        gaps=gaps,
        skill_gaps=skill_gaps,
        next_steps=next_steps,
        recommended_topics=list(dict.fromkeys(recommended_topics)),
    )


def _normalize_question_item(item: Any, index: int, profile: CandidateProfile) -> InterviewQuestion:
    if isinstance(item, str):
        return InterviewQuestion(
            id=f"q{index + 1}",
            question=item,
            competency=profile.interview_focus or profile.desired_role,
            ideal_answer_signals=[profile.desired_role],
        )

    if isinstance(item, dict):
        return InterviewQuestion(
            id=str(item.get("id") or f"q{index + 1}"),
            question=str(item.get("question") or item.get("text") or "Describe your experience relevant to this role."),
            competency=str(item.get("competency") or item.get("topic") or profile.interview_focus or profile.desired_role),
            ideal_answer_signals=[str(signal) for signal in item.get("ideal_answer_signals", item.get("signals", [])) if str(signal).strip()],
        )

    return InterviewQuestion(
        id=f"q{index + 1}",
        question="Describe your experience relevant to this role.",
        competency=profile.interview_focus or profile.desired_role,
        ideal_answer_signals=[profile.desired_role],
    )


def _normalize_skill_gap_item(item: Any) -> SkillGap:
    if isinstance(item, str):
        return SkillGap(skill=item, reason=f"The interview response did not provide enough evidence for {item}.", priority=3)
    if isinstance(item, dict):
        return SkillGap(
            skill=str(item.get("skill") or item.get("topic") or "General improvement"),
            reason=str(item.get("reason") or "The interview response suggested a skill gap."),
            priority=int(item.get("priority", 3)),
        )
    return SkillGap(skill="General improvement", reason="The evaluation output was not well formed.", priority=3)


def generate_interview_questions(profile: CandidateProfile, question_count: int) -> tuple[list[InterviewQuestion], str]:
    fallback_payload = {"questions": _fallback_questions(profile, question_count)}
    system_prompt = (
        "You create tailored interview questions for an AI interview system. "
        "Return JSON only with a `questions` array. Each question should include `id`, `question`, `competency`, and `ideal_answer_signals`."
    )
    user_prompt = json.dumps(
        {
            "candidate_profile": profile.model_dump(),
            "question_count": question_count,
        },
        indent=2,
    )

    payload, used_openai = _call_openai_json(system_prompt, user_prompt, fallback_payload)
    items = payload.get("questions", fallback_payload["questions"])
    if not isinstance(items, list):
        items = fallback_payload["questions"]
    questions = [_normalize_question_item(item, index, profile) for index, item in enumerate(items[:question_count])]
    return questions, ("openai" if used_openai else "fallback")


def evaluate_interview(
    profile: CandidateProfile,
    questions: list[InterviewQuestion],
    answers: list[InterviewAnswer],
    interviewer_notes: str | None,
) -> tuple[InterviewEvaluation, str]:
    fallback_evaluation = _fallback_evaluation(profile, questions, answers, interviewer_notes)
    fallback_payload = fallback_evaluation.model_dump()
    system_prompt = (
        "You analyze interview answers for a candidate and return JSON only. "
        "The JSON must include score, summary, strengths, gaps, skill_gaps, next_steps, and recommended_topics. "
        "Keep the result practical and tailored to learning recommendations."
    )
    user_prompt = json.dumps(
        {
            "candidate_profile": profile.model_dump(),
            "questions": [question.model_dump() for question in questions],
            "answers": [answer.model_dump() for answer in answers],
            "interviewer_notes": interviewer_notes,
        },
        indent=2,
    )

    payload, used_openai = _call_openai_json(system_prompt, user_prompt, fallback_payload)
    score = int(payload.get("score", fallback_evaluation.score))
    summary = str(payload.get("summary", fallback_evaluation.summary))
    strengths = [str(item) for item in payload.get("strengths", fallback_evaluation.strengths) if str(item).strip()]
    gaps = [str(item) for item in payload.get("gaps", fallback_evaluation.gaps) if str(item).strip()]
    skill_gaps = [_normalize_skill_gap_item(item) for item in payload.get("skill_gaps", [gap.model_dump() for gap in fallback_evaluation.skill_gaps])]
    next_steps = [str(item) for item in payload.get("next_steps", fallback_evaluation.next_steps) if str(item).strip()]
    recommended_topics = [
        str(item)
        for item in payload.get("recommended_topics", fallback_evaluation.recommended_topics)
        if str(item).strip()
    ]

    return (
        InterviewEvaluation(
            score=score,
            summary=summary,
            strengths=strengths or fallback_evaluation.strengths,
            gaps=gaps or fallback_evaluation.gaps,
            skill_gaps=skill_gaps or fallback_evaluation.skill_gaps,
            next_steps=next_steps or fallback_evaluation.next_steps,
            recommended_topics=list(dict.fromkeys(recommended_topics or fallback_evaluation.recommended_topics)),
        ),
        ("openai" if used_openai else "fallback"),
    )
