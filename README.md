# CareerPilot AI — AI-Powered Career Development Platform

CareerPilot AI is a full-stack, responsive web application that guides students through their complete career development journey:

**Student Profile → Career Discovery → Career Matches → Skill Assessment → Skill Gap Analysis → Personalized Learning Roadmap → Progress Tracking**

---

## Key Features

- **Dark Navy & Purple Gradient Dashboard**: Responsive sidebar navigation (desktop, tablet, and mobile drawer), KPI progress rings, skill readiness bars, and activity feed.
- **Secure Authentication & Database Persistence**: PBKDF2-HMAC-SHA256 password hashing, HTTP-only session cookies, and SQLite relational persistence (`careerpilot.db`) with strict user-scoped access control.
- **Career Discovery Questionnaire**: Evaluates student interests, favourite subjects, technical skills, working style, and career aspirations.
- **8+ Seeded Career Paths**: Software Developer, Data Scientist, AI Engineer, Cybersecurity Analyst, Embedded Systems Engineer, Electronics Engineer, UI/UX Designer, and Cloud Engineer—each with required skill levels (0–5), education suggestions, and career opportunities.
- **Skill Assessment & Skill Gap Analysis**: Interactive 0–5 proficiency ratings compared against target career requirements, showing current level, required level, gap difference, and priority badges (`Critical`, `High`, `Moderate`, `On Track`).
- **Personalized 3-Stage Learning Roadmap**: Generates Beginner, Intermediate, and Advanced stages with learning topics, suggested projects, practice activities, estimated durations, and persistent milestone checkboxes.
- **Transparent AI Integration + Rule-Based Fallback**: Supports live **Google Gemini** or **OpenAI** APIs when configured via environment variables, and automatically falls back to a deterministic rule-based engine when no API key is set or an external AI service is unavailable—always labeling the exact source (`gemini`, `openai`, or `rule_based`).

---

## Technology Stack

- **Backend**: Python 3.14, FastAPI, Uvicorn, Pydantic, HTTPX
- **Database**: SQLite (`sqlite3`) with normalized schema (`users`, `sessions`, `student_profiles`, `careers`, `skills`, `career_required_skills`, `discovery_responses`, `skill_assessments`, `learning_roadmaps`, `roadmap_progress`, `activity_logs`)
- **Frontend**: Vanilla HTML5, CSS3 (custom dark navy/purple glassmorphic theme), ES6+ JavaScript SPA with inline SVG charts
- **Testing**: Pytest + FastAPI `TestClient`

---

## Project Setup & Running Locally

### 1. Navigate to the project directory
```powershell
cd path\to\careerpilot-ai
```

### 2. Create & activate virtual environment (if not already created)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. (Optional) Configure AI & Security Environment Variables
Copy `.env.example` to `.env` (or set environment variables in your shell):
- `GEMINI_API_KEY` — Optional Google Gemini API key for live AI career discovery and roadmap generation.
- `OPENAI_API_KEY` — Optional OpenAI API key.
- `CAREERPILOT_SECRET_KEY` — Secret key used for session token hashing in production.

> If neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is set, CareerPilot AI runs cleanly using its built-in rule-based engine and clearly labels outputs as `rule_based`.

### 4. Start the Server
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open **http://127.0.0.1:8000** in your browser.

Create a new student account to explore the application. Demo credentials, if used for local testing, should not be published.

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Deployment Requirements

1. Set a strong `CAREERPILOT_SECRET_KEY` environment variable.
2. Run behind a reverse proxy (e.g., Nginx / Caddy / cloud platform) with HTTPS enabled so session cookies are transmitted securely.
3. Configure `CAREERPILOT_DB_PATH` to a persistent volume path (or swap `get_db()` to PostgreSQL for multi-instance horizontal scaling).
4. Optionally set `GEMINI_API_KEY` or `OPENAI_API_KEY` for live LLM responses.
