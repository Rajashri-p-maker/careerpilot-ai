"""End-to-end tests for CareerPilot AI student journeys and access controls."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_careerpilot.db"
    monkeypatch.setenv("CAREERPILOT_DB_PATH", str(db_file))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def test_complete_student_journey_and_access_control(client: TestClient):
    # 1. Unauthenticated requests to protected endpoints must fail with 401
    assert client.get("/api/dashboard").status_code == 401
    assert client.get("/api/profile").status_code == 401

    # 2. Register a new student
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Priya Nair",
            "email": "priya@student.edu",
            "password": "StrongPassword123",
        },
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["user"]["email"] == "priya@student.edu"

    # 3. Update Student Profile
    prof_resp = client.put(
        "/api/profile",
        json={
            "full_name": "Priya Nair",
            "degree": "B.Tech",
            "branch_major": "Electronics & Communication",
            "year_of_study": "3rd Year",
            "university": "Tech University",
            "bio": "Interested in firmware and microcontrollers.",
            "career_goal": "Become an Embedded Systems Engineer",
            "preferred_work_style": "Hands-On Hardware & Building",
            "target_career_id": None,
        },
    )
    assert prof_resp.status_code == 200
    assert prof_resp.json()["profile"]["branch_major"] == "Electronics & Communication"

    # 4. Career Discovery (Rule-Based Fallback when no API key)
    disc_resp = client.post(
        "/api/discovery/analyze",
        json={
            "interests": ["Embedded Systems & IoT", "Electronics & Hardware"],
            "favourite_subjects": ["Digital Electronics", "Physics & Circuits"],
            "technical_skills": ["C Programming", "Digital Electronics"],
            "working_style": "Hands-On Hardware & Building",
            "aspirations": "Build real-time firmware for robotics and IoT microcontrollers.",
        },
    )
    assert disc_resp.status_code == 200
    analysis = disc_resp.json()["analysis"]
    assert analysis["ai_source"] == "rule_based"
    assert len(analysis["recommendations"]) == 4
    top_slugs = [r["slug"] for r in analysis["recommendations"]]
    assert "embedded-systems-engineer" in top_slugs

    # 5. Career Matches — verify all 8 required careers exist & select target
    careers_resp = client.get("/api/careers")
    assert careers_resp.status_code == 200
    careers = careers_resp.json()["careers"]
    titles = {c["title"] for c in careers}
    expected_titles = {
        "Software Developer",
        "Data Scientist",
        "AI Engineer",
        "Cybersecurity Analyst",
        "Embedded Systems Engineer",
        "Electronics Engineer",
        "UI/UX Designer",
        "Cloud Engineer",
    }
    assert expected_titles.issubset(titles)

    embedded = next(c for c in careers if c["slug"] == "embedded-systems-engineer")
    sel_resp = client.post(f"/api/careers/{embedded['id']}/select")
    assert sel_resp.status_code == 200
    assert sel_resp.json()["target_career_id"] == embedded["id"]

    # 6. Skill Assessment (0-5 scale + validation)
    skills_resp = client.get("/api/skills")
    assert skills_resp.status_code == 200
    skills = skills_resp.json()["skills"]
    c_skill = next(s for s in skills if s["name"] == "C Programming")
    de_skill = next(s for s in skills if s["name"] == "Digital Electronics")

    # Reject out-of-range rating (>5)
    bad_assess = client.put(
        "/api/skills/assess",
        json={"ratings": [{"skill_id": c_skill["id"], "current_level": 7}]},
    )
    assert bad_assess.status_code == 422

    good_assess = client.put(
        "/api/skills/assess",
        json={
            "ratings": [
                {"skill_id": c_skill["id"], "current_level": 3},
                {"skill_id": de_skill["id"], "current_level": 4},
            ]
        },
    )
    assert good_assess.status_code == 200

    # 7. Skill Gap Analysis
    gap_resp = client.get(f"/api/skill-gap?career_id={embedded['id']}")
    assert gap_resp.status_code == 200
    gap_data = gap_resp.json()
    assert gap_data["career"]["id"] == embedded["id"]
    de_gap = next(g for g in gap_data["gaps"] if g["skill_name"] == "Digital Electronics")
    assert de_gap["current_level"] == 4
    assert de_gap["required_level"] == 4
    assert de_gap["gap"] == 0
    assert de_gap["priority"] == "On Track"

    # 8. Personalized Learning Roadmap & Milestone Persistence
    rm_resp = client.post("/api/roadmap/generate", json={"career_id": embedded["id"]})
    assert rm_resp.status_code == 200
    roadmap = rm_resp.json()["roadmap"]
    assert roadmap["ai_source"] == "rule_based"
    assert [s["stage"] for s in roadmap["stages"]] == ["Beginner", "Intermediate", "Advanced"]
    first_item = roadmap["stages"][0]["items"][0]

    toggle_resp = client.patch(
        f"/api/roadmap/{roadmap['id']}/items/{first_item['id']}",
        json={"completed": True, "notes": "Finished initial module"},
    )
    assert toggle_resp.status_code == 200
    assert toggle_resp.json()["roadmap"]["completed_items"] == 1

    # 9. Dashboard & Progress Tracking
    dash_resp = client.get("/api/dashboard")
    assert dash_resp.status_code == 200
    dash = dash_resp.json()
    assert dash["metrics"]["roadmap_completed_items"] == 1
    assert dash["metrics"]["career_readiness_score"] > 0

    prog_resp = client.get("/api/progress")
    assert prog_resp.status_code == 200
    assert len(prog_resp.json()["activity_logs"]) >= 4

    # 10. Cross-user access control: another user cannot modify Priya's roadmap
    client.post("/api/auth/logout")
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Other User",
            "email": "other@student.edu",
            "password": "OtherPassword123",
        },
    )
    forbidden_toggle = client.patch(
        f"/api/roadmap/{roadmap['id']}/items/{first_item['id']}",
        json={"completed": False},
    )
    assert forbidden_toggle.status_code == 404
