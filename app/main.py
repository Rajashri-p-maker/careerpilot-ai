"""FastAPI application and REST API for CareerPilot AI."""

from __future__ import annotations

import json
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from app.ai_service import analyze_career_discovery, generate_learning_roadmap
from app.auth import (
    SESSION_COOKIE_NAME,
    create_session,
    extract_token,
    get_current_user,
    log_activity,
    revoke_session,
)
from app.database import get_db, hash_password, init_db, utc_now_iso, verify_password

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="CareerPilot AI", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ---------------------------------------------------------------------------
# Pydantic Request Models
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    email: str = Field(..., min_length=5, max_length=150)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Please enter a valid email address.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=150)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    degree: str = Field(default="", max_length=100)
    branch_major: str = Field(default="", max_length=120)
    year_of_study: str = Field(default="", max_length=60)
    university: str = Field(default="", max_length=150)
    bio: str = Field(default="", max_length=600)
    career_goal: str = Field(default="", max_length=300)
    preferred_work_style: str = Field(default="Collaborative & Hybrid", max_length=80)
    target_career_id: int | None = None


class DiscoveryRequest(BaseModel):
    interests: list[str] = Field(..., min_length=1)
    favourite_subjects: list[str] = Field(..., min_length=1)
    technical_skills: list[str] = Field(default_factory=list)
    working_style: str = Field(..., min_length=2, max_length=100)
    aspirations: str = Field(..., min_length=5, max_length=800)


class SkillRatingItem(BaseModel):
    skill_id: int
    current_level: int = Field(..., ge=0, le=5)


class SkillAssessmentRequest(BaseModel):
    ratings: list[SkillRatingItem] = Field(..., min_length=1)


class RoadmapGenerateRequest(BaseModel):
    career_id: int | None = None


class RoadmapItemToggleRequest(BaseModel):
    completed: bool
    notes: str = Field(default="", max_length=500)


# ---------------------------------------------------------------------------
# Internal Data Helpers
# ---------------------------------------------------------------------------


def _get_user_profile(conn: Any, user_id: int) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT p.*, u.full_name, u.email, c.title AS target_career_title, c.slug AS target_career_slug
        FROM users u
        LEFT JOIN student_profiles p ON p.user_id = u.id
        LEFT JOIN careers c ON c.id = p.target_career_id
        WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Student profile not found.")
    return dict(row)


def _get_user_skill_map(conn: Any, user_id: int) -> dict[int, int]:
    rows = conn.execute(
        "SELECT skill_id, current_level FROM skill_assessments WHERE user_id = ?",
        (user_id,),
    ).fetchall()
    return {r["skill_id"]: r["current_level"] for r in rows}


def _get_user_skill_name_map(conn: Any, user_id: int) -> dict[str, int]:
    rows = conn.execute(
        """
        SELECT s.name, sa.current_level
        FROM skill_assessments sa
        JOIN skills s ON s.id = sa.skill_id
        WHERE sa.user_id = ?
        """,
        (user_id,),
    ).fetchall()
    return {r["name"]: r["current_level"] for r in rows}


def _load_careers_with_skills(conn: Any) -> list[dict[str, Any]]:
    career_rows = conn.execute("SELECT * FROM careers ORDER BY id ASC").fetchall()
    req_rows = conn.execute(
        """
        SELECT crs.career_id, crs.skill_id, crs.required_level, crs.importance_weight,
               s.name AS skill_name, s.category AS skill_category, s.description AS skill_description
        FROM career_required_skills crs
        JOIN skills s ON s.id = crs.skill_id
        ORDER BY crs.importance_weight DESC, s.name ASC
        """
    ).fetchall()

    skills_by_career: dict[int, list[dict[str, Any]]] = {}
    for r in req_rows:
        skills_by_career.setdefault(r["career_id"], []).append(dict(r))

    result = []
    for c in career_rows:
        item = dict(c)
        item["education_suggestions"] = json.loads(item["education_suggestions"])
        item["career_opportunities"] = json.loads(item["career_opportunities"])
        item["keywords"] = json.loads(item["keywords"])
        item["required_skills"] = skills_by_career.get(item["id"], [])
        result.append(item)
    return result


def _compute_career_readiness(career: dict[str, Any], user_skill_map: dict[int, int]) -> int:
    req_skills = career.get("required_skills", [])
    if not req_skills:
        return 0
    total_weight = sum(s["importance_weight"] for s in req_skills)
    earned_weight = 0.0
    for s in req_skills:
        cur = user_skill_map.get(s["skill_id"], 0)
        ratio = min(1.0, cur / max(s["required_level"], 1))
        earned_weight += ratio * s["importance_weight"]
    return round((earned_weight / total_weight) * 100)


def _compute_skill_gaps(career: dict[str, Any], user_skill_map: dict[int, int]) -> list[dict[str, Any]]:
    gaps = []
    for s in career.get("required_skills", []):
        current = user_skill_map.get(s["skill_id"], 0)
        required = s["required_level"]
        diff = max(0, required - current)
        if diff == 0:
            priority = "On Track"
        elif diff >= 3:
            priority = "Critical"
        elif diff == 2:
            priority = "High"
        else:
            priority = "Moderate"

        gaps.append(
            {
                "skill_id": s["skill_id"],
                "skill_name": s["skill_name"],
                "skill_category": s["skill_category"],
                "current_level": current,
                "required_level": required,
                "gap": diff,
                "priority": priority,
                "readiness_pct": min(100, round((current / max(required, 1)) * 100)),
            }
        )
    gaps.sort(key=lambda g: (g["gap"], g["required_level"]), reverse=True)
    return gaps


def _resolve_target_career(conn: Any, user_id: int, requested_career_id: int | None) -> dict[str, Any]:
    careers = _load_careers_with_skills(conn)
    if requested_career_id is not None:
        for c in careers:
            if c["id"] == requested_career_id:
                return c
        raise HTTPException(status_code=404, detail="Requested career not found.")

    profile = _get_user_profile(conn, user_id)
    if profile.get("target_career_id"):
        for c in careers:
            if c["id"] == profile["target_career_id"]:
                return c

    # Fallback to highest readiness career
    user_skills = _get_user_skill_map(conn, user_id)
    careers.sort(key=lambda c: _compute_career_readiness(c, user_skills), reverse=True)
    return careers[0]


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
        path="/",
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.get("/")
def serve_index():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health_check():
    has_gemini = bool(os.getenv("GEMINI_API_KEY", "").strip())
    has_openai = bool(os.getenv("OPENAI_API_KEY", "").strip())
    return {
        "status": "ok",
        "ai_provider_configured": "gemini" if has_gemini else ("openai" if has_openai else "rule_based"),
    }


@app.post("/api/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, response: Response):
    now = utc_now_iso()
    with get_db() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (payload.email,)).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")

        cur = conn.execute(
            "INSERT INTO users (email, password_hash, full_name, created_at) VALUES (?, ?, ?, ?)",
            (payload.email, hash_password(payload.password), payload.full_name, now),
        )
        user_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO student_profiles (user_id, preferred_work_style, updated_at)
            VALUES (?, 'Collaborative & Hybrid', ?)
            """,
            (user_id, now),
        )
        conn.execute(
            "INSERT INTO activity_logs (user_id, action_type, description, created_at) VALUES (?, ?, ?, ?)",
            (user_id, "account_created", "Registered new CareerPilot AI student account", now),
        )
        profile = _get_user_profile(conn, user_id)

    token, _ = create_session(user_id)
    _set_session_cookie(response, token)
    return {"user": profile, "token": token}


@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response):
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE email = ?", (payload.email,)).fetchone()
        if not user or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(status_code=401, detail="Invalid email or password.")
        profile = _get_user_profile(conn, user["id"])

    token, _ = create_session(user["id"])
    _set_session_cookie(response, token)
    return {"user": profile, "token": token}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    token = extract_token(request)
    if token:
        revoke_session(token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"message": "Signed out successfully."}


@app.get("/api/auth/me")
def get_me(current_user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        profile = _get_user_profile(conn, current_user["id"])
    return {"user": profile}


@app.get("/api/profile")
def get_profile(current_user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        return {"profile": _get_user_profile(conn, current_user["id"])}


@app.put("/api/profile")
def update_profile(payload: ProfileUpdateRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    now = utc_now_iso()
    with get_db() as conn:
        if payload.target_career_id is not None:
            exists = conn.execute("SELECT id FROM careers WHERE id = ?", (payload.target_career_id,)).fetchone()
            if not exists:
                raise HTTPException(status_code=400, detail="Selected target career does not exist.")

        conn.execute("UPDATE users SET full_name = ? WHERE id = ?", (payload.full_name.strip(), user_id))
        conn.execute(
            """
            UPDATE student_profiles
            SET degree = ?, branch_major = ?, year_of_study = ?, university = ?,
                bio = ?, career_goal = ?, preferred_work_style = ?,
                target_career_id = ?, updated_at = ?
            WHERE user_id = ?
            """,
            (
                payload.degree.strip(),
                payload.branch_major.strip(),
                payload.year_of_study.strip(),
                payload.university.strip(),
                payload.bio.strip(),
                payload.career_goal.strip(),
                payload.preferred_work_style.strip(),
                payload.target_career_id,
                now,
                user_id,
            ),
        )
        updated = _get_user_profile(conn, user_id)
    log_activity(user_id, "profile_updated", "Updated student profile and academic details")
    return {"profile": updated}


@app.get("/api/careers")
def list_careers(current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        careers = _load_careers_with_skills(conn)
        user_skills = _get_user_skill_map(conn, user_id)
        profile = _get_user_profile(conn, user_id)

        latest_disc = conn.execute(
            "SELECT ai_analysis FROM discovery_responses WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        disc_scores: dict[int, int] = {}
        if latest_disc:
            parsed = json.loads(latest_disc["ai_analysis"])
            for rec in parsed.get("recommendations", []):
                disc_scores[rec["career_id"]] = rec["match_score"]

        for c in careers:
            readiness = _compute_career_readiness(c, user_skills)
            c["readiness_score"] = readiness
            c["match_score"] = disc_scores.get(c["id"], readiness)
            c["is_target"] = c["id"] == profile.get("target_career_id")

    careers.sort(key=lambda c: (c["is_target"], c["match_score"], c["readiness_score"]), reverse=True)
    return {"careers": careers, "target_career_id": profile.get("target_career_id")}


@app.post("/api/careers/{career_id}/select")
def select_target_career(career_id: int, current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        career = conn.execute("SELECT id, title FROM careers WHERE id = ?", (career_id,)).fetchone()
        if not career:
            raise HTTPException(status_code=404, detail="Career not found.")
        conn.execute(
            "UPDATE student_profiles SET target_career_id = ?, updated_at = ? WHERE user_id = ?",
            (career_id, utc_now_iso(), user_id),
        )
    log_activity(user_id, "target_career_selected", f"Selected '{career['title']}' as target career")
    return {"target_career_id": career_id, "target_career_title": career["title"]}


@app.get("/api/discovery")
def get_latest_discovery(current_user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        row = conn.execute(
            "SELECT * FROM discovery_responses WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (current_user["id"],),
        ).fetchone()
        if not row:
            return {"discovery": None}
        data = dict(row)
        data["interests"] = json.loads(data["interests"])
        data["favourite_subjects"] = json.loads(data["favourite_subjects"])
        data["technical_skills"] = json.loads(data["technical_skills"])
        data["ai_analysis"] = json.loads(data["ai_analysis"])
        return {"discovery": data}


@app.post("/api/discovery/analyze")
def submit_discovery(payload: DiscoveryRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        profile = _get_user_profile(conn, user_id)
        careers = _load_careers_with_skills(conn)
        skill_name_map = _get_user_skill_name_map(conn, user_id)

    analysis = analyze_career_discovery(
        profile=profile,
        discovery_input=payload.model_dump(),
        careers=careers,
        skill_ratings=skill_name_map,
    )

    now = utc_now_iso()
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO discovery_responses (
                user_id, interests, favourite_subjects, technical_skills,
                working_style, aspirations, ai_analysis, ai_source, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                json.dumps(payload.interests),
                json.dumps(payload.favourite_subjects),
                json.dumps(payload.technical_skills),
                payload.working_style,
                payload.aspirations.strip(),
                json.dumps(analysis),
                analysis["ai_source"],
                now,
            ),
        )
        # Auto-select top recommended career if user has not set a target yet
        if not profile.get("target_career_id") and analysis.get("recommendations"):
            top_id = analysis["recommendations"][0]["career_id"]
            conn.execute(
                "UPDATE student_profiles SET target_career_id = ?, updated_at = ? WHERE user_id = ?",
                (top_id, now, user_id),
            )
        discovery_id = cur.lastrowid

    top_title = analysis["recommendations"][0]["title"] if analysis.get("recommendations") else "Career Match"
    log_activity(user_id, "discovery_completed", f"Completed Career Discovery (top match: {top_title})")
    return {"id": discovery_id, "analysis": analysis}


@app.get("/api/skills")
def get_skills(current_user: dict[str, Any] = Depends(get_current_user)):
    with get_db() as conn:
        skills = conn.execute("SELECT * FROM skills ORDER BY category ASC, name ASC").fetchall()
        user_map = _get_user_skill_map(conn, current_user["id"])
        result = []
        for s in skills:
            item = dict(s)
            item["current_level"] = user_map.get(item["id"], 0)
            result.append(item)
    return {"skills": result}


@app.put("/api/skills/assess")
def save_skill_assessments(payload: SkillAssessmentRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    now = utc_now_iso()
    with get_db() as conn:
        valid_ids = {r["id"] for r in conn.execute("SELECT id FROM skills").fetchall()}
        for item in payload.ratings:
            if item.skill_id not in valid_ids:
                raise HTTPException(status_code=400, detail=f"Unknown skill_id: {item.skill_id}")
            conn.execute(
                """
                INSERT INTO skill_assessments (user_id, skill_id, current_level, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, skill_id) DO UPDATE SET
                    current_level = excluded.current_level,
                    updated_at = excluded.updated_at
                """,
                (user_id, item.skill_id, item.current_level, now),
            )
    log_activity(user_id, "skills_assessed", f"Updated skill proficiency ratings ({len(payload.ratings)} skills)")
    return {"message": "Skill assessment saved.", "updated_count": len(payload.ratings)}


@app.get("/api/skill-gap")
def get_skill_gap(
    career_id: int | None = Query(default=None),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    user_id = current_user["id"]
    with get_db() as conn:
        career = _resolve_target_career(conn, user_id, career_id)
        user_skills = _get_user_skill_map(conn, user_id)
        gaps = _compute_skill_gaps(career, user_skills)
        readiness = _compute_career_readiness(career, user_skills)
        skills_met = sum(1 for g in gaps if g["gap"] == 0)

    return {
        "career": {
            "id": career["id"],
            "title": career["title"],
            "slug": career["slug"],
            "category": career["category"],
        },
        "readiness_score": readiness,
        "skills_met": skills_met,
        "total_required_skills": len(gaps),
        "gaps": gaps,
    }


def _hydrate_roadmap(conn: Any, user_id: int, roadmap_row: Any) -> dict[str, Any]:
    roadmap = dict(roadmap_row)
    stages = json.loads(roadmap["stages_json"])
    progress_rows = conn.execute(
        "SELECT item_id, completed, notes, completed_at FROM roadmap_progress WHERE user_id = ? AND roadmap_id = ?",
        (user_id, roadmap["id"]),
    ).fetchall()
    prog_map = {r["item_id"]: dict(r) for r in progress_rows}

    total_items = 0
    completed_items = 0
    for stage in stages:
        for item in stage.get("items", []):
            total_items += 1
            st = prog_map.get(item["id"], {})
            is_done = bool(st.get("completed", 0))
            if is_done:
                completed_items += 1
            item["completed"] = is_done
            item["notes"] = st.get("notes", "")
            item["completed_at"] = st.get("completed_at")

    roadmap["stages"] = stages
    roadmap.pop("stages_json", None)
    roadmap["total_items"] = total_items
    roadmap["completed_items"] = completed_items
    roadmap["completion_pct"] = round((completed_items / total_items) * 100) if total_items else 0
    return roadmap


@app.get("/api/roadmap")
def get_roadmap(
    career_id: int | None = Query(default=None),
    current_user: dict[str, Any] = Depends(get_current_user),
):
    user_id = current_user["id"]
    with get_db() as conn:
        target = _resolve_target_career(conn, user_id, career_id)
        row = conn.execute(
            """
            SELECT r.*, c.title AS career_title
            FROM learning_roadmaps r
            JOIN careers c ON c.id = r.career_id
            WHERE r.user_id = ? AND r.career_id = ?
            ORDER BY r.id DESC LIMIT 1
            """,
            (user_id, target["id"]),
        ).fetchone()
        if not row:
            return {"roadmap": None, "target_career": {"id": target["id"], "title": target["title"]}}
        return {"roadmap": _hydrate_roadmap(conn, user_id, row), "target_career": {"id": target["id"], "title": target["title"]}}


@app.post("/api/roadmap/generate")
def create_roadmap(payload: RoadmapGenerateRequest, current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        profile = _get_user_profile(conn, user_id)
        career = _resolve_target_career(conn, user_id, payload.career_id)
        user_skills = _get_user_skill_map(conn, user_id)
        gaps = _compute_skill_gaps(career, user_skills)

    generated = generate_learning_roadmap(profile=profile, career=career, skill_gaps=gaps)
    now = utc_now_iso()

    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO learning_roadmaps (user_id, career_id, title, summary, stages_json, ai_source, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                career["id"],
                generated["title"],
                generated["summary"],
                json.dumps(generated["stages"]),
                generated["ai_source"],
                now,
            ),
        )
        roadmap_id = cur.lastrowid
        for stage in generated["stages"]:
            for item in stage.get("items", []):
                conn.execute(
                    """
                    INSERT INTO roadmap_progress (user_id, roadmap_id, item_id, stage, completed)
                    VALUES (?, ?, ?, ?, 0)
                    """,
                    (user_id, roadmap_id, item["id"], stage["stage"]),
                )
        row = conn.execute(
            """
            SELECT r.*, c.title AS career_title
            FROM learning_roadmaps r
            JOIN careers c ON c.id = r.career_id
            WHERE r.id = ?
            """,
            (roadmap_id,),
        ).fetchone()
        hydrated = _hydrate_roadmap(conn, user_id, row)
        hydrated["ai_notice"] = generated["ai_notice"]

    log_activity(user_id, "roadmap_generated", f"Generated personalized roadmap for {career['title']}")
    return {"roadmap": hydrated}


@app.patch("/api/roadmap/{roadmap_id}/items/{item_id}")
def toggle_roadmap_item(
    roadmap_id: int,
    item_id: str,
    payload: RoadmapItemToggleRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
):
    user_id = current_user["id"]
    with get_db() as conn:
        owner = conn.execute(
            "SELECT id FROM learning_roadmaps WHERE id = ? AND user_id = ?",
            (roadmap_id, user_id),
        ).fetchone()
        if not owner:
            raise HTTPException(status_code=404, detail="Learning roadmap not found.")

        existing = conn.execute(
            "SELECT id FROM roadmap_progress WHERE roadmap_id = ? AND user_id = ? AND item_id = ?",
            (roadmap_id, user_id, item_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Roadmap item not found.")

        now = utc_now_iso()
        conn.execute(
            """
            UPDATE roadmap_progress
            SET completed = ?, notes = ?, completed_at = ?
            WHERE id = ?
            """,
            (1 if payload.completed else 0, payload.notes.strip(), now if payload.completed else None, existing["id"]),
        )
        row = conn.execute(
            """
            SELECT r.*, c.title AS career_title
            FROM learning_roadmaps r
            JOIN careers c ON c.id = r.career_id
            WHERE r.id = ?
            """,
            (roadmap_id,),
        ).fetchone()
        hydrated = _hydrate_roadmap(conn, user_id, row)

    state_label = "Completed" if payload.completed else "Reopened"
    log_activity(user_id, "milestone_updated", f"{state_label} learning milestone '{item_id}'")
    return {"roadmap": hydrated}


@app.get("/api/dashboard")
def get_dashboard(current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        profile = _get_user_profile(conn, user_id)
        careers = _load_careers_with_skills(conn)
        user_skills = _get_user_skill_map(conn, user_id)
        target_career = _resolve_target_career(conn, user_id, profile.get("target_career_id"))

        gaps = _compute_skill_gaps(target_career, user_skills)
        readiness_score = _compute_career_readiness(target_career, user_skills)
        skills_completed = sum(1 for g in gaps if g["gap"] == 0)
        total_required_skills = len(gaps)

        # Latest roadmap for target career
        roadmap_row = conn.execute(
            """
            SELECT r.*, c.title AS career_title
            FROM learning_roadmaps r
            JOIN careers c ON c.id = r.career_id
            WHERE r.user_id = ? AND r.career_id = ?
            ORDER BY r.id DESC LIMIT 1
            """,
            (user_id, target_career["id"]),
        ).fetchone()
        roadmap = _hydrate_roadmap(conn, user_id, roadmap_row) if roadmap_row else None

        upcoming_goals = []
        if roadmap:
            for stage in roadmap["stages"]:
                for item in stage["items"]:
                    if not item["completed"]:
                        upcoming_goals.append(
                            {
                                "stage": stage["stage"],
                                "title": item["title"],
                                "type": item["type"],
                                "target_skill": item["target_skill"],
                                "estimated_hours": item["estimated_hours"],
                            }
                        )
                        if len(upcoming_goals) >= 4:
                            break
                if len(upcoming_goals) >= 4:
                    break

        # Recommended careers
        latest_disc = conn.execute(
            "SELECT ai_analysis FROM discovery_responses WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        if latest_disc:
            disc_recs = json.loads(latest_disc["ai_analysis"]).get("recommendations", [])
        else:
            disc_recs = []

        if not disc_recs:
            for c in careers:
                disc_recs.append(
                    {
                        "career_id": c["id"],
                        "slug": c["slug"],
                        "title": c["title"],
                        "category": c["category"],
                        "match_score": _compute_career_readiness(c, user_skills),
                    }
                )
            disc_recs.sort(key=lambda r: r["match_score"], reverse=True)
            disc_recs = disc_recs[:4]

        recent_logs = [
            dict(r)
            for r in conn.execute(
                "SELECT action_type, description, created_at FROM activity_logs WHERE user_id = ? ORDER BY id DESC LIMIT 6",
                (user_id,),
            ).fetchall()
        ]

    return {
        "profile": profile,
        "target_career": {
            "id": target_career["id"],
            "title": target_career["title"],
            "category": target_career["category"],
        },
        "metrics": {
            "career_readiness_score": readiness_score,
            "skills_completed": skills_completed,
            "total_required_skills": total_required_skills,
            "learning_progress_pct": roadmap["completion_pct"] if roadmap else 0,
            "roadmap_completed_items": roadmap["completed_items"] if roadmap else 0,
            "roadmap_total_items": roadmap["total_items"] if roadmap else 0,
        },
        "recommended_careers": disc_recs[:4],
        "upcoming_goals": upcoming_goals,
        "skill_gaps_preview": gaps[:5],
        "recent_activity": recent_logs,
    }


@app.get("/api/progress")
def get_progress(current_user: dict[str, Any] = Depends(get_current_user)):
    user_id = current_user["id"]
    with get_db() as conn:
        profile = _get_user_profile(conn, user_id)
        target_career = _resolve_target_career(conn, user_id, profile.get("target_career_id"))
        user_skills = _get_user_skill_map(conn, user_id)
        gaps = _compute_skill_gaps(target_career, user_skills)
        readiness = _compute_career_readiness(target_career, user_skills)

        roadmap_row = conn.execute(
            """
            SELECT r.*, c.title AS career_title
            FROM learning_roadmaps r
            JOIN careers c ON c.id = r.career_id
            WHERE r.user_id = ? AND r.career_id = ?
            ORDER BY r.id DESC LIMIT 1
            """,
            (user_id, target_career["id"]),
        ).fetchone()
        roadmap = _hydrate_roadmap(conn, user_id, roadmap_row) if roadmap_row else None

        stage_breakdown = []
        if roadmap:
            for st in roadmap["stages"]:
                items = st.get("items", [])
                done = sum(1 for i in items if i["completed"])
                stage_breakdown.append(
                    {
                        "stage": st["stage"],
                        "duration": st["duration"],
                        "completed": done,
                        "total": len(items),
                        "pct": round((done / len(items)) * 100) if items else 0,
                    }
                )

        logs = [
            dict(r)
            for r in conn.execute(
                "SELECT action_type, description, created_at FROM activity_logs WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                (user_id,),
            ).fetchall()
        ]

    return {
        "target_career": {"id": target_career["id"], "title": target_career["title"]},
        "readiness_score": readiness,
        "roadmap": roadmap,
        "stage_breakdown": stage_breakdown,
        "skill_gaps": gaps,
        "activity_logs": logs,
    }
