# CareerPilot AI

An AI-powered career development platform built for the **UnsaidTalks AI-Powered Career Development Platform Hackathon**. CareerPilot AI helps students discover tailored career paths, assess their current skills, pinpoint exact skill gaps, follow a milestone-driven learning roadmap with hands-on projects, and track readiness over time.

---

## Live Links & Demo

- **Live Deployed Application:** https://careerpilot-ai-br5c.onrender.com
- **Screen Recording (Demo Walkthrough):** https://drive.google.com/file/d/1jc4o7arsWBgNFA9_XBANufqgn20ElPwr/view?usp=sharing
- **GitHub Repository:** https://github.com/Rajashri-p-maker/careerpilot-ai

---

## Project Overview & Core Features

CareerPilot AI guides students from initial career exploration to interview and opportunity readiness in a single unified web application:

1. **Student Authentication & Profile Management:** Secure registration and login with isolated per-student data storing academic background, interests, skills, and target career roles.
2. **Career Discovery Wizard:** Interactive questionnaire analyzing a student's academic stream, interests, strengths, and aspirations to recommend aligned career paths.
3. **Career Path Matching:** Ranks best-fit roles (such as AI Engineer, Software Developer, Data Scientist, UI/UX Designer, Cybersecurity Analyst, and Cloud Engineer) with match scores, required competencies, and industry outlook.
4. **Skill Assessment (`0–5` Proficiency Scale):** Evaluates current technical and foundational competencies across core domains.
5. **Skill Gap Analysis:** Compares assessed skill levels against the target career's requirements and prioritizes deficits into **Critical Gap**, **High Priority**, and **Moderate Gap** categories.
6. **Personalized AI Learning Roadmap & Practical Projects:** Generates a structured **Beginner → Intermediate → Advanced** roadmap complete with hands-on mini-projects, portfolio applications, capstone ideas, and interview preparation milestones.
7. **Progress Tracking & Readiness Dashboard:** Displays an overall Career Readiness Score, stage completion breakdown, skill readiness metrics, and activity history.

---

## Tech Stack

- **Backend:** Python 3, FastAPI, Uvicorn
- **Database:** SQLite (`app/database.py`) with per-user session and data isolation
- **Frontend:** HTML5, CSS3, Vanilla JavaScript (`static/`)
- **Testing:** Pytest, HTTPX (`tests/test_journeys.py`)
- **Hosting & Version Control:** Render (Cloud Web Service), Git & GitHub

---

## AI Tools, APIs, Models & Third-Party Services Used

- **Dual-Engine Recommendation Architecture (`app/ai_service.py`):**
  - Supports optional integration
