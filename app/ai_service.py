"""AI integration service with Gemini/OpenAI support and transparent rule-based fallback."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx


def _extract_json_block(text: str) -> dict[str, Any] | None:
    """Parse JSON from an LLM response, stripping markdown fences if present."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    try:
        data = json.loads(cleaned)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _call_live_ai(prompt: str) -> tuple[dict[str, Any] | None, str | None, str | None]:
    """
    Attempt to call Gemini or OpenAI if an API key is configured.
    Returns (parsed_json, provider_name, failure_reason).
    """
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4},
        }
        try:
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                body = resp.json()
                text = body["candidates"][0]["content"]["parts"][0]["text"]
                parsed = _extract_json_block(text)
                if parsed:
                    return parsed, "gemini", None
                return None, None, "Gemini returned non-JSON output"
        except Exception as exc:
            return None, None, f"Gemini unavailable: {exc}"

    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        url = "https://api.openai.com/v1/chat/completions"
        headers = {"Authorization": f"Bearer {openai_key}", "Content-Type": "application/json"}
        payload = {
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": "You are CareerPilot AI, an expert student career advisor. Return valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.4,
        }
        try:
            with httpx.Client(timeout=18.0) as client:
                resp = client.post(url, headers=headers, json=payload)
                resp.raise_for_status()
                body = resp.json()
                text = body["choices"][0]["message"]["content"]
                parsed = _extract_json_block(text)
                if parsed:
                    return parsed, "openai", None
                return None, None, "OpenAI returned non-JSON output"
        except Exception as exc:
            return None, None, f"OpenAI unavailable: {exc}"

    return None, None, "No external AI API key configured"


def _rule_based_discovery(
    profile: dict[str, Any],
    discovery_input: dict[str, Any],
    careers: list[dict[str, Any]],
    skill_ratings: dict[str, int],
) -> dict[str, Any]:
    """Deterministic career matching engine using student interests, subjects, skills, and aspirations."""
    interests = [s.lower() for s in discovery_input.get("interests", [])]
    subjects = [s.lower() for s in discovery_input.get("favourite_subjects", [])]
    tech_skills = [s.lower() for s in discovery_input.get("technical_skills", [])]
    work_style = discovery_input.get("working_style", "").lower()
    aspirations = discovery_input.get("aspirations", "").lower()

    combined_tokens = " ".join(interests + subjects + tech_skills + [work_style, aspirations])

    scored_careers = []
    for career in careers:
        keywords = [k.lower() for k in career.get("keywords", [])]
        req_skills = career.get("required_skills", [])

        # 1. Keyword & Interest Alignment (0-45 pts)
        keyword_hits = sum(1 for kw in keywords if kw in combined_tokens)
        keyword_score = min(45.0, (keyword_hits / max(len(keywords), 1)) * 65.0 + (8.0 if keyword_hits > 0 else 0.0))

        # 2. Technical & Skill Rating Alignment (0-40 pts)
        total_weight = sum(s["importance_weight"] for s in req_skills) or 1.0
        weighted_skill_fit = 0.0
        strengths = []
        growth_areas = []
        for s in req_skills:
            sname = s["skill_name"]
            req_lvl = s["required_level"]
            cur_lvl = skill_ratings.get(sname, 0)
            if sname.lower() in tech_skills and cur_lvl == 0:
                cur_lvl = 2  # baseline credit if student listed it in discovery
            ratio = min(1.0, cur_lvl / max(req_lvl, 1))
            weighted_skill_fit += ratio * s["importance_weight"]
            if cur_lvl >= req_lvl:
                strengths.append(f"{sname} ({cur_lvl}/{req_lvl})")
            elif req_lvl - cur_lvl >= 2:
                growth_areas.append(f"{sname} (need +{req_lvl - cur_lvl})")

        skill_score = (weighted_skill_fit / total_weight) * 40.0

        # 3. Working style & subject bonus (0-15 pts)
        style_bonus = 7.0
        if "research" in work_style and career["slug"] in ("ai-engineer", "data-scientist"):
            style_bonus = 14.0
        elif "hands-on" in work_style and career["slug"] in ("embedded-systems-engineer", "electronics-engineer", "software-developer"):
            style_bonus = 14.0
        elif "creative" in work_style and career["slug"] in ("ui-ux-designer", "software-developer"):
            style_bonus = 14.0
        elif "analytical" in work_style and career["slug"] in ("cybersecurity-analyst", "data-scientist", "cloud-engineer"):
            style_bonus = 14.0

        total_score = round(min(98.0, max(28.0, keyword_score + skill_score + style_bonus)))

        reason_parts = []
        if keyword_hits > 0:
            reason_parts.append("Strong alignment with your selected interests and favourite subjects")
        if strengths:
            reason_parts.append(f"Solid foundation in {', '.join(strengths[:2])}")
        if growth_areas:
            reason_parts.append(f"Key growth opportunity in {', '.join(growth_areas[:2])}")
        if not reason_parts:
            reason_parts.append("Balanced option that expands your current technical profile")

        scored_careers.append(
            {
                "career_id": career["id"],
                "slug": career["slug"],
                "title": career["title"],
                "category": career["category"],
                "match_score": total_score,
                "match_reason": ". ".join(reason_parts) + ".",
                "strengths": strengths[:3] if strengths else ["Transferable problem-solving mindset"],
                "growth_areas": growth_areas[:3] if growth_areas else ["Deepen domain-specific projects"],
            }
        )

    scored_careers.sort(key=lambda c: c["match_score"], reverse=True)
    top_matches = scored_careers[:4]

    branch = profile.get("branch_major") or "your academic background"
    top_title = top_matches[0]["title"] if top_matches else "Software Developer"
    summary = (
        f"Based on your {branch} background, interests in {', '.join(discovery_input.get('interests', [])[:3]) or 'technology'}, "
        f"and preferred '{discovery_input.get('working_style', 'Collaborative')}' working style, "
        f"{top_title} stands out as your strongest fit ({top_matches[0]['match_score']}% match)."
    )

    return {
        "summary": summary,
        "recommendations": top_matches,
    }


def analyze_career_discovery(
    profile: dict[str, Any],
    discovery_input: dict[str, Any],
    careers: list[dict[str, Any]],
    skill_ratings: dict[str, int],
) -> dict[str, Any]:
    """Run live AI career discovery analysis with automatic rule-based fallback."""
    career_briefs = [
        {"id": c["id"], "slug": c["slug"], "title": c["title"], "category": c["category"]}
        for c in careers
    ]
    prompt = (
        "Analyze this student profile and career discovery questionnaire. "
        "Return JSON with keys: 'summary' (string, 2-3 sentences) and 'recommendations' "
        "(array of top 4 objects from the provided careers list, each with: "
        "'career_id', 'slug', 'title', 'category', 'match_score' (integer 0-100), "
        "'match_reason' (1-2 sentences), 'strengths' (array of strings), 'growth_areas' (array of strings)).\n\n"
        f"Student Profile: {json.dumps(profile)}\n"
        f"Discovery Answers: {json.dumps(discovery_input)}\n"
        f"Current Skill Ratings (0-5): {json.dumps(skill_ratings)}\n"
        f"Available Careers: {json.dumps(career_briefs)}"
    )

    ai_data, provider, reason = _call_live_ai(prompt)
    if ai_data and isinstance(ai_data.get("recommendations"), list) and len(ai_data["recommendations"]) > 0:
        return {
            "ai_source": provider,
            "ai_notice": f"Analyzed by live {provider.upper()} AI based on your profile and questionnaire.",
            "summary": ai_data.get("summary", ""),
            "recommendations": ai_data["recommendations"][:4],
        }

    fallback = _rule_based_discovery(profile, discovery_input, careers, skill_ratings)
    notice = (
        "Analyzed by CareerPilot Rule-Based Engine (no external AI API key configured)."
        if reason == "No external AI API key configured"
        else f"Analyzed by CareerPilot Rule-Based Fallback ({reason})."
    )
    return {
        "ai_source": "rule_based",
        "ai_notice": notice,
        "summary": fallback["summary"],
        "recommendations": fallback["recommendations"],
    }


def _rule_based_roadmap(
    profile: dict[str, Any],
    career: dict[str, Any],
    skill_gaps: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a personalized 3-stage learning roadmap tailored to the student's actual skill gaps."""
    # Sort gaps by largest deficit first
    sorted_gaps = sorted(skill_gaps, key=lambda g: (g["gap"], g["required_level"]), reverse=True)
    priority_skills = [g["skill_name"] for g in sorted_gaps if g["gap"] > 0]
    if not priority_skills:
        priority_skills = [g["skill_name"] for g in sorted_gaps[:3]] or ["Core Domain Mastery"]

    top_gap_1 = priority_skills[0]
    top_gap_2 = priority_skills[1] if len(priority_skills) > 1 else top_gap_1
    top_gap_3 = priority_skills[2] if len(priority_skills) > 2 else top_gap_2
    career_title = career["title"]

    stages = [
        {
            "stage": "Beginner",
            "duration": "3–4 Weeks",
            "focus": f"Build core fundamentals in {top_gap_1} and {top_gap_2} for {career_title}.",
            "items": [
                {
                    "id": "beg-topic-1",
                    "type": "topic",
                    "title": f"Foundations of {top_gap_1}",
                    "description": f"Master core concepts, syntax/principles, and mental models in {top_gap_1} to close your initial gap.",
                    "target_skill": top_gap_1,
                    "estimated_hours": 10,
                },
                {
                    "id": "beg-practice-1",
                    "type": "practice",
                    "title": f"{top_gap_1} Guided Drills & Exercises",
                    "description": f"Complete 15–20 structured exercises focusing on common patterns and edge cases in {top_gap_1}.",
                    "target_skill": top_gap_1,
                    "estimated_hours": 8,
                },
                {
                    "id": "beg-topic-2",
                    "type": "topic",
                    "title": f"Core Principles of {top_gap_2}",
                    "description": f"Study foundational workflows and terminology in {top_gap_2} required for entry-level {career_title} work.",
                    "target_skill": top_gap_2,
                    "estimated_hours": 8,
                },
                {
                    "id": "beg-project-1",
                    "type": "project",
                    "title": f"Starter {career_title} Mini-Project",
                    "description": f"Build a clean, documented starter project applying {top_gap_1} and {top_gap_2} end-to-end.",
                    "target_skill": top_gap_1,
                    "estimated_hours": 12,
                },
            ],
        },
        {
            "stage": "Intermediate",
            "duration": "4–6 Weeks",
            "focus": f"Apply {top_gap_2} and {top_gap_3} to realistic {career_title} workflows.",
            "items": [
                {
                    "id": "int-topic-1",
                    "type": "topic",
                    "title": f"Applied {top_gap_2} & System Patterns",
                    "description": f"Move beyond basics into debugging, performance, and industry best practices for {top_gap_2}.",
                    "target_skill": top_gap_2,
                    "estimated_hours": 12,
                },
                {
                    "id": "int-topic-2",
                    "type": "topic",
                    "title": f"Integrating {top_gap_3} in Real Workflows",
                    "description": f"Combine {top_gap_3} with your existing strengths to solve multi-step problems.",
                    "target_skill": top_gap_3,
                    "estimated_hours": 10,
                },
                {
                    "id": "int-practice-1",
                    "type": "practice",
                    "title": "Case Study & Debugging Challenges",
                    "description": f"Analyze 3 real-world {career_title} scenarios, diagnose bottlenecks, and write concise technical notes.",
                    "target_skill": "Problem Solving",
                    "estimated_hours": 10,
                },
                {
                    "id": "int-project-1",
                    "type": "project",
                    "title": f"Portfolio-Grade {career_title} Application",
                    "description": f"Design, implement, and test a multi-module project with automated checks and clear README documentation.",
                    "target_skill": top_gap_2,
                    "estimated_hours": 18,
                },
            ],
        },
        {
            "stage": "Advanced",
            "duration": "4–6 Weeks",
            "focus": f"Achieve job-ready depth, architecture, and interview readiness for {career_title}.",
            "items": [
                {
                    "id": "adv-topic-1",
                    "type": "topic",
                    "title": f"Production Architecture & Scaling for {career_title}",
                    "description": "Learn reliability, security, optimization, and trade-off analysis expected in industry roles.",
                    "target_skill": top_gap_1,
                    "estimated_hours": 14,
                },
                {
                    "id": "adv-practice-1",
                    "type": "practice",
                    "title": "Mock Technical Interviews & Design Reviews",
                    "description": "Practice explaining architectural decisions, trade-offs, and project outcomes clearly.",
                    "target_skill": "Communication",
                    "estimated_hours": 8,
                },
                {
                    "id": "adv-project-1",
                    "type": "project",
                    "title": f"Capstone {career_title} System",
                    "description": f"Ship a complete, deployed capstone showcasing mastery across {', '.join(priority_skills[:3])}.",
                    "target_skill": top_gap_3,
                    "estimated_hours": 24,
                },
            ],
        },
    ]

    summary = (
        f"Personalized 11–16 week roadmap for {career_title}, prioritized around your highest-impact skill gaps: "
        f"{', '.join(priority_skills[:3])}."
    )
    return {
        "title": f"{career_title} Personalized Roadmap",
        "summary": summary,
        "stages": stages,
    }


def generate_learning_roadmap(
    profile: dict[str, Any],
    career: dict[str, Any],
    skill_gaps: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a personalized 3-stage learning roadmap using live AI or rule-based fallback."""
    prompt = (
        "Generate a personalized 3-stage learning roadmap for a student pursuing this target career. "
        "Return JSON with keys: 'title' (string), 'summary' (string), and 'stages' (array of 3 objects for "
        "Beginner, Intermediate, Advanced). Each stage must have: 'stage', 'duration', 'focus', and 'items' "
        "(array of 3-4 objects with 'id', 'type' ('topic'|'project'|'practice'), 'title', 'description', "
        "'target_skill', 'estimated_hours' integer).\n\n"
        f"Student Profile: {json.dumps(profile)}\n"
        f"Target Career: {career['title']} - {career['description']}\n"
        f"Skill Gaps: {json.dumps(skill_gaps)}"
    )

    ai_data, provider, reason = _call_live_ai(prompt)
    if ai_data and isinstance(ai_data.get("stages"), list) and len(ai_data["stages"]) >= 3:
        return {
            "ai_source": provider,
            "ai_notice": f"Generated by live {provider.upper()} AI tailored to your skill gaps.",
            "title": ai_data.get("title", f"{career['title']} Personalized Roadmap"),
            "summary": ai_data.get("summary", ""),
            "stages": ai_data["stages"],
        }

    fallback = _rule_based_roadmap(profile, career, skill_gaps)
    notice = (
        "Generated by CareerPilot Rule-Based Engine (no external AI API key configured)."
        if reason == "No external AI API key configured"
        else f"Generated by CareerPilot Rule-Based Fallback ({reason})."
    )
    return {
        "ai_source": "rule_based",
        "ai_notice": notice,
        "title": fallback["title"],
        "summary": fallback["summary"],
        "stages": fallback["stages"],
    }
