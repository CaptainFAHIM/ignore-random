AI Interview System

Backend: FastAPI
Frontend: React

## Backend

The backend lives in `backend/` and exposes these endpoints:

* `GET /health` - runtime health check
* `POST /api/interviews` - generate a tailored interview session
* `GET /api/interviews/{session_id}` - inspect a saved interview session
* `POST /api/interviews/{session_id}/submit` - evaluate answers and return course recommendations
* `POST /api/recommendations/courses` - generate course recommendations directly from a candidate profile and skill gaps

## API Documentation

Base URL when running locally:

* `http://127.0.0.1:8000`

All POST requests must send JSON with `Content-Type: application/json`.

### 1. Health Check

`GET /health`

Use this to confirm the API is running.

Example response:

```json
{
	"status": "ok",
	"openai_enabled": true,
	"model": "gpt-5.4-mini"
}
```

### 2. Create an Interview Session

`POST /api/interviews`

This creates a new interview session and returns interview questions.

Example request body:

```json
{
	"candidate_profile": {
		"desired_role": "Backend Engineer",
		"experience_level": "mid",
		"current_skills": ["Python", "SQL"],
		"target_skills": ["FastAPI", "System Design"],
		"industry": "SaaS",
		"interview_focus": "backend"
	},
	"question_count": 5
}
```

Example response includes:

* `session_id` - save this for later
* `questions` - interview questions to ask the candidate
* `source` - `openai` or `fallback`

### 3. Get an Existing Session

`GET /api/interviews/{session_id}`

Use this if you want to fetch the saved questions and answers for a session.

Example:

* `GET /api/interviews/1b9d9d3f-5d1a-4e7f-9f6c-2d2f4d8e8a1d`

### 4. Submit Answers and Get Evaluation

`POST /api/interviews/{session_id}/submit`

Send the candidate’s answers here. The API returns:

* a score
* strengths and gaps
* skill gaps
* next steps
* recommended courses

Example request body:

```json
{
	"answers": [
		{
			"question_id": "q1",
			"answer": "I structure React apps with reusable components and clear state boundaries."
		},
		{
			"question_id": "q2",
			"answer": "I profile the app, remove unnecessary re-renders, and optimize expensive components."
		}
	],
	"interviewer_notes": "Candidate communicates clearly but needs stronger system design depth."
}
```

### 5. Get Course Recommendations Directly

`POST /api/recommendations/courses`

Use this when you already know the candidate profile and skill gaps, and you want course suggestions without running a full interview.

Example request body:

```json
{
	"candidate_profile": {
		"desired_role": "Backend Engineer",
		"experience_level": "mid",
		"current_skills": ["Python", "SQL"],
		"target_skills": ["FastAPI", "System Design"],
		"industry": "SaaS",
		"interview_focus": "backend"
	},
	"skill_gaps": ["System Design", "API Design"],
	"recommended_topics": ["FastAPI", "Scalability"],
	"max_courses": 5
}
```

### Common Request Shape

Most routes use the same profile object:

* `desired_role` - the job the candidate wants
* `experience_level` - usually `junior`, `mid`, or `senior`
* `current_skills` - what the candidate already knows
* `target_skills` - what they should improve
* `industry` - optional context
* `interview_focus` - optional topic for the interview

### Quick Test Flow

1. Call `POST /api/interviews`.
2. Save the returned `session_id`.
3. Ask the candidate the returned questions.
4. Send the answers to `POST /api/interviews/{session_id}/submit`.
5. Use the returned courses to suggest learning paths.

## Setup

1. Copy `backend/.env.example` to `backend/.env` and add your OpenAI key.
2. Install backend dependencies with `pip install -r backend/requirements.txt`.
3. Run the API with `uvicorn app.main:app --reload` from inside the `backend/` folder.

The API uses OpenAI when `OPENAI_API_KEY` is present and falls back to deterministic interview and recommendation output when it is not.