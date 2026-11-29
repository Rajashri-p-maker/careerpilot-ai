"""SQLite database initialization, schema management, and seed data for CareerPilot AI."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "careerpilot.db"


def get_db_path() -> Path:
    """Return the configured SQLite database path."""
    env_path = os.getenv("CAREERPILOT_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Yield a SQLite connection with foreign keys and Row factory enabled."""
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a per-user random salt."""
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 200_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        scheme, salt, hex_digest = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt)
        return hmac.compare_digest(candidate, stored_hash)
    except ValueError:
        return False


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS student_profiles (
    user_id INTEGER PRIMARY KEY,
    degree TEXT NOT NULL DEFAULT '',
    branch_major TEXT NOT NULL DEFAULT '',
    year_of_study TEXT NOT NULL DEFAULT '',
    university TEXT NOT NULL DEFAULT '',
    bio TEXT NOT NULL DEFAULT '',
    career_goal TEXT NOT NULL DEFAULT '',
    preferred_work_style TEXT NOT NULL DEFAULT 'Collaborative & Hybrid',
    target_career_id INTEGER,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (target_career_id) REFERENCES careers(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS careers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    education_suggestions TEXT NOT NULL,
    career_opportunities TEXT NOT NULL,
    avg_salary_range TEXT NOT NULL,
    growth_outlook TEXT NOT NULL,
    keywords TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS skills (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS career_required_skills (
    career_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    required_level INTEGER NOT NULL CHECK (required_level BETWEEN 1 AND 5),
    importance_weight REAL NOT NULL DEFAULT 1.0,
    PRIMARY KEY (career_id, skill_id),
    FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS discovery_responses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    interests TEXT NOT NULL,
    favourite_subjects TEXT NOT NULL,
    technical_skills TEXT NOT NULL,
    working_style TEXT NOT NULL,
    aspirations TEXT NOT NULL,
    ai_analysis TEXT NOT NULL,
    ai_source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS skill_assessments (
    user_id INTEGER NOT NULL,
    skill_id INTEGER NOT NULL,
    current_level INTEGER NOT NULL CHECK (current_level BETWEEN 0 AND 5),
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, skill_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (skill_id) REFERENCES skills(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS learning_roadmaps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    career_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    stages_json TEXT NOT NULL,
    ai_source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (career_id) REFERENCES careers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS roadmap_progress (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    roadmap_id INTEGER NOT NULL,
    item_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    notes TEXT NOT NULL DEFAULT '',
    completed_at TEXT,
    UNIQUE (user_id, roadmap_id, item_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (roadmap_id) REFERENCES learning_roadmaps(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    description TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
"""

SEED_SKILLS = [
    ("Python", "Programming", "General-purpose programming, scripting, automation, and data/AI libraries."),
    ("C Programming", "Programming", "Low-level memory management, pointers, systems, and firmware programming."),
    ("Mathematics", "Core Foundations", "Linear algebra, calculus, probability, statistics, and discrete math."),
    ("Communication", "Soft Skills", "Technical writing, team collaboration, stakeholder updates, and presentations."),
    ("Problem Solving", "Core Foundations", "Analytical breakdown, debugging, algorithmic thinking, and root-cause analysis."),
    ("Data Structures", "Computer Science", "Arrays, trees, graphs, hash tables, and algorithmic complexity."),
    ("Digital Electronics", "Hardware & ECE", "Logic gates, combinational/sequential circuits, timing, and microarchitecture."),
    ("SQL & Databases", "Data & Backend", "Relational modeling, complex queries, indexing, and data persistence."),
    ("Machine Learning", "AI & Data", "Supervised/unsupervised learning, model evaluation, and neural networks."),
    ("Web Development", "Software Engineering", "Frontend/backend web architecture, REST APIs, HTML/CSS/JS, and security."),
    ("Networking & Security", "Security & Infra", "TCP/IP, protocols, threat modeling, vulnerability assessment, and defense."),
    ("Cloud & DevOps", "Cloud & Infra", "Containers, CI/CD, cloud compute/storage, IAM, and infrastructure as code."),
    ("UI/UX Design", "Design & Product", "User research, wireframing, prototyping, accessibility, and design systems."),
    ("Embedded Systems & Microcontrollers", "Hardware & ECE", "RTOS, GPIO/UART/SPI/I2C, timers, interrupts, and firmware debugging."),
    ("Circuit Design & PCB", "Hardware & ECE", "Analog/digital schematics, SPICE simulation, PCB layout, and signal integrity."),
    ("Linux & Systems", "Systems & Infra", "Shell scripting, process management, permissions, and system administration."),
]

SEED_CAREERS = [
    {
        "slug": "software-developer",
        "title": "Software Developer",
        "category": "Software & Web",
        "description": "Design, build, test, and maintain scalable applications, APIs, and distributed software systems across web, mobile, and backend platforms.",
        "education_suggestions": [
            "B.Tech / B.E. in Computer Science or Software Engineering",
            "Full-stack web & API architecture certifications",
            "Open-source contributions and system design practice",
        ],
        "career_opportunities": [
            "Backend / Full-Stack Engineer",
            "Frontend Platform Developer",
            "Software Development Engineer (SDE)",
            "API & Microservices Architect",
        ],
        "avg_salary_range": "$85,000 – $145,000",
        "growth_outlook": "Very High (+25% 10-yr outlook)",
        "keywords": ["coding", "apps", "web", "software", "backend", "frontend", "algorithms", "building products"],
        "skills": [
            ("Python", 4, 1.2),
            ("Data Structures", 4, 1.3),
            ("Problem Solving", 5, 1.3),
            ("Web Development", 4, 1.2),
            ("SQL & Databases", 3, 1.0),
            ("Communication", 4, 0.9),
        ],
    },
    {
        "slug": "data-scientist",
        "title": "Data Scientist",
        "category": "Data & Analytics",
        "description": "Extract actionable insights from complex datasets using statistical modeling, data visualization, experimentation, and predictive machine learning.",
        "education_suggestions": [
            "B.Tech / B.S. in Data Science, Statistics, or Computer Science",
            "Applied Statistics & SQL Analytics coursework",
            "Kaggle competitions & end-to-end analytics portfolio",
        ],
        "career_opportunities": [
            "Data Scientist",
            "Product / Decision Scientist",
            "Quantitative Analyst",
            "Business Intelligence Lead",
        ],
        "avg_salary_range": "$95,000 – $155,000",
        "growth_outlook": "Very High (+35% 10-yr outlook)",
        "keywords": ["data", "statistics", "analytics", "math", "insights", "visualization", "research", "modeling"],
        "skills": [
            ("Python", 4, 1.3),
            ("Mathematics", 5, 1.3),
            ("SQL & Databases", 4, 1.2),
            ("Machine Learning", 4, 1.2),
            ("Problem Solving", 4, 1.0),
            ("Communication", 4, 1.0),
        ],
    },
    {
        "slug": "ai-engineer",
        "title": "AI Engineer",
        "category": "Artificial Intelligence",
        "description": "Architect, train, fine-tune, and deploy production AI systems including deep learning models, LLM applications, RAG pipelines, and intelligent agents.",
        "education_suggestions": [
            "B.Tech / M.S. in AI, Machine Learning, or Computer Science",
            "Deep Learning & Generative AI specializations",
            "Production ML deployment (MLOps) & vector database projects",
        ],
        "career_opportunities": [
            "AI / Machine Learning Engineer",
            "LLM & Agentic Systems Engineer",
            "Computer Vision / NLP Engineer",
            "Applied AI Research Engineer",
        ],
        "avg_salary_range": "$110,000 – $180,000",
        "growth_outlook": "Explosive (+40% 10-yr outlook)",
        "keywords": ["ai", "artificial intelligence", "deep learning", "llm", "neural networks", "automation", "ml"],
        "skills": [
            ("Python", 5, 1.4),
            ("Machine Learning", 5, 1.4),
            ("Mathematics", 4, 1.2),
            ("Data Structures", 4, 1.1),
            ("Problem Solving", 5, 1.2),
            ("Cloud & DevOps", 3, 0.9),
        ],
    },
    {
        "slug": "cybersecurity-analyst",
        "title": "Cybersecurity Analyst",
        "category": "Security & Defense",
        "description": "Protect organizations against cyber threats by monitoring networks, conducting vulnerability assessments, responding to incidents, and hardening systems.",
        "education_suggestions": [
            "B.Tech / B.S. in Cybersecurity, Computer Science, or IT",
            "CompTIA Security+, eJPT, or Blue Team Level 1",
            "Capture The Flag (CTF) & home lab SIEM practice",
        ],
        "career_opportunities": [
            "SOC / Cybersecurity Analyst",
            "Incident Response Specialist",
            "Penetration Tester",
            "Security Operations Engineer",
        ],
        "avg_salary_range": "$85,000 – $140,000",
        "growth_outlook": "Very High (+32% 10-yr outlook)",
        "keywords": ["security", "hacking", "defense", "networks", "privacy", "forensics", "linux", "cyber"],
        "skills": [
            ("Networking & Security", 5, 1.4),
            ("Linux & Systems", 4, 1.3),
            ("Problem Solving", 4, 1.2),
            ("Python", 3, 1.0),
            ("Communication", 4, 1.0),
            ("Cloud & DevOps", 3, 0.9),
        ],
    },
    {
        "slug": "embedded-systems-engineer",
        "title": "Embedded Systems Engineer",
        "category": "Hardware & Firmware",
        "description": "Develop real-time firmware and low-level software for microcontrollers, IoT devices, robotics, automotive controllers, and consumer hardware.",
        "education_suggestions": [
            "B.Tech / B.E. in Electronics, ECE, or Computer Engineering",
            "ARM Cortex-M / ESP32 / RTOS hands-on firmware labs",
            "Hardware-software co-design & debugging with oscilloscopes/logic analyzers",
        ],
        "career_opportunities": [
            "Embedded Firmware Engineer",
            "IoT Systems Developer",
            "Robotics Control Engineer",
            "Automotive Embedded Engineer",
        ],
        "avg_salary_range": "$85,000 – $140,000",
        "growth_outlook": "High (+18% 10-yr outlook)",
        "keywords": ["embedded", "firmware", "iot", "microcontroller", "c programming", "hardware", "robotics"],
        "skills": [
            ("C Programming", 5, 1.4),
            ("Embedded Systems & Microcontrollers", 5, 1.4),
            ("Digital Electronics", 4, 1.2),
            ("Problem Solving", 4, 1.1),
            ("Data Structures", 3, 0.9),
            ("Communication", 3, 0.8),
        ],
    },
    {
        "slug": "electronics-engineer",
        "title": "Electronics Engineer",
        "category": "Hardware & ECE",
        "description": "Design, simulate, prototype, and test electronic circuits, PCBs, power systems, and semiconductor/VLSI hardware components.",
        "education_suggestions": [
            "B.Tech / B.E. in Electronics & Communication (ECE) or Electrical Engineering",
            "PCB Design (KiCad / Altium) & SPICE simulation training",
            "VLSI / FPGA & signal integrity coursework",
        ],
        "career_opportunities": [
            "Hardware Design Engineer",
            "PCB & Analog/Digital Engineer",
            "VLSI / RTL Verification Engineer",
            "Test & Validation Engineer",
        ],
        "avg_salary_range": "$80,000 – $135,000",
        "growth_outlook": "Steady High (+15% 10-yr outlook)",
        "keywords": ["electronics", "circuits", "pcb", "vlsi", "semiconductors", "hardware", "physics", "signals"],
        "skills": [
            ("Digital Electronics", 5, 1.4),
            ("Circuit Design & PCB", 5, 1.4),
            ("Mathematics", 4, 1.2),
            ("C Programming", 3, 1.0),
            ("Problem Solving", 4, 1.1),
            ("Communication", 3, 0.9),
        ],
    },
    {
        "slug": "ui-ux-designer",
        "title": "UI/UX Designer",
        "category": "Design & Product",
        "description": "Craft intuitive, accessible, and visually compelling digital experiences through user research, information architecture, wireframing, and interactive prototypes.",
        "education_suggestions": [
            "B.Des / B.Tech / B.A. in Design, HCI, or Computer Science",
            "Google UX Design Certificate & Figma Design Systems mastery",
            "Case-study portfolio covering research, usability testing, and UI polish",
        ],
        "career_opportunities": [
            "Product Designer",
            "UI/UX Designer",
            "UX Researcher",
            "Design Systems Specialist",
        ],
        "avg_salary_range": "$75,000 – $130,000",
        "growth_outlook": "High (+20% 10-yr outlook)",
        "keywords": ["design", "ui", "ux", "creativity", "visual", "figma", "user research", "product"],
        "skills": [
            ("UI/UX Design", 5, 1.5),
            ("Communication", 5, 1.3),
            ("Problem Solving", 4, 1.1),
            ("Web Development", 3, 1.0),
            ("Python", 1, 0.5),
        ],
    },
    {
        "slug": "cloud-engineer",
        "title": "Cloud Engineer",
        "category": "Cloud & Infrastructure",
        "description": "Design, automate, and operate resilient cloud infrastructure, Kubernetes clusters, CI/CD pipelines, and scalable distributed deployments.",
        "education_suggestions": [
            "B.Tech / B.S. in Computer Science, IT, or Cloud Computing",
            "AWS Solutions Architect / GCP Associate / Azure Administrator",
            "Terraform, Docker, Kubernetes & Linux lab projects",
        ],
        "career_opportunities": [
            "Cloud Infrastructure Engineer",
            "DevOps / Platform Engineer",
            "Site Reliability Engineer (SRE)",
            "Cloud Solutions Architect",
        ],
        "avg_salary_range": "$95,000 – $160,000",
        "growth_outlook": "Very High (+28% 10-yr outlook)",
        "keywords": ["cloud", "devops", "aws", "kubernetes", "docker", "infrastructure", "automation", "linux"],
        "skills": [
            ("Cloud & DevOps", 5, 1.4),
            ("Linux & Systems", 4, 1.3),
            ("Networking & Security", 4, 1.2),
            ("Python", 3, 1.0),
            ("Problem Solving", 4, 1.1),
            ("Communication", 4, 0.9),
        ],
    },
]


def init_db() -> None:
    """Create tables if needed and seed default careers, skills, and demo student."""
    with get_db() as conn:
        conn.executescript(SCHEMA_SQL)

        # Seed skills
        skill_id_map: dict[str, int] = {}
        for name, category, desc in SEED_SKILLS:
            conn.execute(
                """
                INSERT INTO skills (name, category, description)
                VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    category = excluded.category,
                    description = excluded.description
                """,
                (name, category, desc),
            )
        for row in conn.execute("SELECT id, name FROM skills"):
            skill_id_map[row["name"]] = row["id"]

        # Seed careers & required skills
        career_id_map: dict[str, int] = {}
        for career in SEED_CAREERS:
            conn.execute(
                """
                INSERT INTO careers (
                    slug, title, category, description,
                    education_suggestions, career_opportunities,
                    avg_salary_range, growth_outlook, keywords
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    title = excluded.title,
                    category = excluded.category,
                    description = excluded.description,
                    education_suggestions = excluded.education_suggestions,
                    career_opportunities = excluded.career_opportunities,
                    avg_salary_range = excluded.avg_salary_range,
                    growth_outlook = excluded.growth_outlook,
                    keywords = excluded.keywords
                """,
                (
                    career["slug"],
                    career["title"],
                    career["category"],
                    career["description"],
                    json.dumps(career["education_suggestions"]),
                    json.dumps(career["career_opportunities"]),
                    career["avg_salary_range"],
                    career["growth_outlook"],
                    json.dumps(career["keywords"]),
                ),
            )
            row = conn.execute("SELECT id FROM careers WHERE slug = ?", (career["slug"],)).fetchone()
            career_id = row["id"]
            career_id_map[career["slug"]] = career_id

            for skill_name, req_level, weight in career["skills"]:
                skill_id = skill_id_map[skill_name]
                conn.execute(
                    """
                    INSERT INTO career_required_skills (career_id, skill_id, required_level, importance_weight)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(career_id, skill_id) DO UPDATE SET
                        required_level = excluded.required_level,
                        importance_weight = excluded.importance_weight
                    """,
                    (career_id, skill_id, req_level, weight),
                )

        # Seed demo student if no users exist yet
        demo_email = "alex@careerpilot.edu"
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
        if not existing:
            now = utc_now_iso()
            cur = conn.execute(
                "INSERT INTO users (email, password_hash, full_name, created_at) VALUES (?, ?, ?, ?)",
                (demo_email, hash_password("CareerPilot2026!"), "Alex Rivera", now),
            )
            demo_user_id = cur.lastrowid
            ai_career_id = career_id_map["ai-engineer"]
            conn.execute(
                """
                INSERT INTO student_profiles (
                    user_id, degree, branch_major, year_of_study, university,
                    bio, career_goal, preferred_work_style, target_career_id, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    demo_user_id,
                    "B.Tech",
                    "Computer Science & Engineering",
                    "3rd Year",
                    "National Institute of Technology",
                    "Curious engineering student exploring AI systems, backend APIs, and applied machine learning.",
                    "Become an AI Engineer building reliable, human-centered intelligent systems.",
                    "Collaborative & Hybrid",
                    ai_career_id,
                    now,
                ),
            )
            demo_ratings = {
                "Python": 4,
                "C Programming": 2,
                "Mathematics": 3,
                "Communication": 4,
                "Problem Solving": 4,
                "Data Structures": 3,
                "Digital Electronics": 2,
                "SQL & Databases": 3,
                "Machine Learning": 2,
                "Web Development": 3,
                "Cloud & DevOps": 1,
            }
            for skill_name, level in demo_ratings.items():
                if skill_name in skill_id_map:
                    conn.execute(
                        """
                        INSERT INTO skill_assessments (user_id, skill_id, current_level, updated_at)
                        VALUES (?, ?, ?, ?)
                        """,
                        (demo_user_id, skill_id_map[skill_name], level, now),
                    )
            conn.execute(
                """
                INSERT INTO activity_logs (user_id, action_type, description, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (demo_user_id, "profile_created", "Initialized demo student profile for Alex Rivera", now),
            )
