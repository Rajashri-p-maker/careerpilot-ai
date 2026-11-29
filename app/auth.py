"""Session-based authentication and access control helpers for CareerPilot AI."""

from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, status

from app.database import get_db, utc_now_iso

SESSION_COOKIE_NAME = "careerpilot_session"
SESSION_TTL_DAYS = 7


def _hash_token(raw_token: str) -> str:
    secret = os.getenv("CAREERPILOT_SECRET_KEY", "careerpilot-dev-secret-key")
    return hashlib.sha256(f"{secret}:{raw_token}".encode("utf-8")).hexdigest()


def create_session(user_id: int) -> tuple[str, str]:
    """Create a new server-side session and return (raw_token, expires_at_iso)."""
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(days=SESSION_TTL_DAYS)).isoformat()

    with get_db() as conn:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, expires_at, now.isoformat()),
        )
    return raw_token, expires_at


def revoke_session(raw_token: str) -> None:
    """Delete a session token from the database."""
    token_hash = _hash_token(raw_token)
    with get_db() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))


def extract_token(request: Request) -> str | None:
    """Extract session token from HTTP-only cookie or Authorization Bearer header."""
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    return None


def get_current_user(request: Request) -> dict[str, Any]:
    """FastAPI dependency returning the authenticated user or raising 401."""
    raw_token = extract_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )

    token_hash = _hash_token(raw_token)
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.email, u.full_name, u.created_at, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()

        if not row:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session. Please sign in again.",
            )

        expires_at = datetime.fromisoformat(row["expires_at"])
        if expires_at < datetime.now(timezone.utc):
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired. Please sign in again.",
            )

        return {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "created_at": row["created_at"],
        }


def log_activity(user_id: int, action_type: str, description: str) -> None:
    """Record a student activity event in the database."""
    with get_db() as conn:
        conn.execute(
            "INSERT INTO activity_logs (user_id, action_type, description, created_at) VALUES (?, ?, ?, ?)",
            (user_id, action_type, description, utc_now_iso()),
        )
