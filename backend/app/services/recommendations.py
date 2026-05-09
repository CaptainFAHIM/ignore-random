from __future__ import annotations

import re

from ..catalog import COURSE_CATALOG
from ..models import CandidateProfile, CourseRecommendation, CourseRecommendationRequest


def _normalize_terms(*values: str) -> set[str]:
    tokens: set[str] = set()
    for value in values:
        for token in re.split(r"[^a-z0-9+]+", value.lower()):
            token = token.strip()
            if token:
                tokens.add(token)
    return tokens


def _course_score(course: dict[str, object], query_terms: set[str], profile: CandidateProfile) -> int:
    tags = _normalize_terms(course["title"], course["provider"], *course.get("skill_tags", []))
    overlap = tags.intersection(query_terms)
    role_terms = _normalize_terms(profile.desired_role, profile.experience_level, profile.interview_focus or "")
    score = len(overlap) * 10 + len(tags.intersection(role_terms)) * 4

    if "beginner" in profile.experience_level.lower() and course.get("difficulty") == "beginner":
        score += 4
    if "senior" in profile.experience_level.lower() and course.get("difficulty") in {"intermediate", "advanced"}:
        score += 3
    return score


def recommend_courses_from_profile(
    candidate_profile: CandidateProfile,
    skill_gaps: list[str],
    recommended_topics: list[str],
    max_courses: int,
) -> tuple[list[CourseRecommendation], list[str]]:
    query_terms = _normalize_terms(
        candidate_profile.desired_role,
        candidate_profile.experience_level,
        candidate_profile.interview_focus or "",
        *candidate_profile.current_skills,
        *candidate_profile.target_skills,
        *skill_gaps,
        *recommended_topics,
    )

    scored_courses = sorted(
        COURSE_CATALOG,
        key=lambda course: _course_score(course, query_terms, candidate_profile),
        reverse=True,
    )

    selected_courses: list[CourseRecommendation] = []
    matched_topics: list[str] = []
    used_titles: set[str] = set()

    for course in scored_courses:
        title = str(course["title"])
        if title in used_titles:
            continue

        course_tags = _normalize_terms(title, str(course["provider"]), *course.get("skill_tags", []))
        overlap = sorted(course_tags.intersection(query_terms))
        if not overlap and selected_courses:
            continue

        selected_courses.append(
            CourseRecommendation(
                title=title,
                provider=str(course["provider"]),
                url=str(course.get("url")) if course.get("url") else None,
                description=f"A focused course to strengthen {', '.join(overlap[:3]) if overlap else candidate_profile.desired_role}.",
                relevance=(
                    f"Matches the interview gaps around {', '.join(overlap[:3])}"
                    if overlap
                    else f"Supports readiness for {candidate_profile.desired_role}."
                ),
                difficulty=str(course.get("difficulty")) if course.get("difficulty") else None,
                estimated_duration_hours=int(course.get("estimated_duration_hours")) if course.get("estimated_duration_hours") else None,
                priority=min(5, max(1, 5 - len(selected_courses) + 1)),
            )
        )
        matched_topics.extend(overlap)
        used_titles.add(title)

        if len(selected_courses) >= max_courses:
            break

    if not selected_courses:
        selected_courses = [
            CourseRecommendation(
                title="Interview Readiness Review",
                provider="AI Interview System",
                description="A general preparation track aligned to the role profile.",
                relevance=f"Covers preparation for {candidate_profile.desired_role}.",
                priority=3,
            )
        ]
        matched_topics = [candidate_profile.desired_role]

    deduped_topics = list(dict.fromkeys(matched_topics))
    return selected_courses, deduped_topics


def recommend_courses(
    request: CourseRecommendationRequest,
) -> tuple[list[CourseRecommendation], list[str]]:
    topics = list(dict.fromkeys([*request.skill_gaps, *request.recommended_topics]))
    return recommend_courses_from_profile(
        candidate_profile=request.candidate_profile,
        skill_gaps=request.skill_gaps,
        recommended_topics=topics,
        max_courses=request.max_courses,
    )
