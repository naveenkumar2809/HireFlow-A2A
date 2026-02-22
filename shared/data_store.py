"""
Shared Data Store
-----------------
A simple JSON-file backed shared state used by all agents and the Flask API.
Each agent reads/writes to this store to share job postings, applications,
schedules, and assessments across the pipeline.

Also manages users with roles: 'admin' and 'applicant'.
"""

import hashlib
import json
import os
import threading
from datetime import datetime
from typing import Any

STORE_PATH = os.path.join(os.path.dirname(__file__), "store.json")
_lock = threading.Lock()

# ─── Default seeded users ─────────────────────────────────────────────────────
_DEFAULT_USERS = [
    {
        "id": "user_admin_1",
        "email": "admin@hiresystem.ai",
        "password_hash": hashlib.sha256("admin123".encode()).hexdigest(),
        "role": "admin",
        "name": "System Admin",
        "created_at": "2026-02-22T00:00:00",
        "is_active": True,
    },
    {
        "id": "user_applicant_1",
        "email": "applicant@example.com",
        "password_hash": hashlib.sha256("applicant123".encode()).hexdigest(),
        "role": "applicant",
        "name": "Demo Applicant",
        "created_at": "2026-02-22T00:00:00",
        "is_active": True,
    },
]


def _empty_store() -> dict:
    return {
        "jobs": [],
        "applications": [],
        "schedules": [],
        "assessments": [],
        "hr_decisions": [],
        "users": list(_DEFAULT_USERS),  # seed on fresh store
    }


def _load() -> dict:
    if not os.path.exists(STORE_PATH):
        return _empty_store()
    with open(STORE_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    # Back-fill users key if store was created before auth was added
    if "users" not in data:
        data["users"] = list(_DEFAULT_USERS)
        _save(data)
    return data


def _save(data: dict) -> None:
    with open(STORE_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_all() -> dict:
    with _lock:
        return _load()


# ─── User Management ──────────────────────────────────────────────────────────

def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()


def get_users() -> list:
    """Return all users (passwords excluded for safety)."""
    with _lock:
        users = _load().get("users", [])
    return [{k: v for k, v in u.items() if k != "password_hash"} for u in users]


def get_user_by_email(email: str) -> dict | None:
    """Return full user record including password_hash (internal use only)."""
    with _lock:
        users = _load().get("users", [])
    return next((u for u in users if u["email"].lower() == email.lower()), None)


def get_user_by_id(user_id: str) -> dict | None:
    with _lock:
        users = _load().get("users", [])
    user = next((u for u in users if u["id"] == user_id), None)
    if user:
        return {k: v for k, v in user.items() if k != "password_hash"}
    return None


def register_user(email: str, password: str, name: str, role: str = "applicant") -> dict:
    """
    Register a new user. Role must be 'admin' or 'applicant'.
    Raises ValueError on duplicate email or bad role.
    """
    if role not in ("admin", "applicant"):
        raise ValueError(f"Invalid role '{role}'. Must be 'admin' or 'applicant'.")

    with _lock:
        data = _load()
        existing = next((u for u in data["users"] if u["email"].lower() == email.lower()), None)
        if existing:
            raise ValueError(f"Email '{email}' is already registered.")

        users = data.get("users", [])
        new_user = {
            "id": f"user_{role[0]}_{len(users) + 1}_{int(datetime.now().timestamp())}",
            "email": email.lower().strip(),
            "password_hash": _hash_password(password),
            "role": role,
            "name": name.strip(),
            "created_at": datetime.now().isoformat(),
            "is_active": True,
        }
        users.append(new_user)
        data["users"] = users
        _save(data)
        # Return without password
        return {k: v for k, v in new_user.items() if k != "password_hash"}


def authenticate_user(email: str, password: str) -> dict | None:
    """Verify credentials. Returns safe user dict (no hash) or None."""
    user = get_user_by_email(email)
    if not user:
        return None
    if not user.get("is_active", True):
        return None
    if user["password_hash"] != _hash_password(password):
        return None
    return {k: v for k, v in user.items() if k != "password_hash"}


def update_user(user_id: str, updates: dict) -> dict | None:
    """Admin-only: update user fields (cannot update password here)."""
    forbidden = {"id", "password_hash", "email", "created_at"}
    updates = {k: v for k, v in updates.items() if k not in forbidden}
    with _lock:
        data = _load()
        for i, u in enumerate(data["users"]):
            if u["id"] == user_id:
                data["users"][i].update(updates)
                _save(data)
                return {k: v for k, v in data["users"][i].items() if k != "password_hash"}
    return None


def deactivate_user(user_id: str) -> bool:
    """Admin-only: soft-delete a user."""
    result = update_user(user_id, {"is_active": False})
    return result is not None


# ─── Job Posting ──────────────────────────────────────────────────────────────

def add_job(job: dict) -> dict:
    with _lock:
        data = _load()
        job["id"] = f"job_{len(data['jobs']) + 1}_{int(datetime.now().timestamp())}"
        job["posted_at"] = datetime.now().isoformat()
        job["status"] = "open"
        data["jobs"].append(job)
        _save(data)
        return job


def get_jobs() -> list:
    with _lock:
        return _load()["jobs"]


def get_job(job_id: str) -> dict | None:
    jobs = get_jobs()
    return next((j for j in jobs if j["id"] == job_id), None)


# ─── Applications ─────────────────────────────────────────────────────────────

def add_application(application: dict) -> dict:
    with _lock:
        data = _load()
        application["id"] = f"app_{len(data['applications']) + 1}_{int(datetime.now().timestamp())}"
        application["applied_at"] = datetime.now().isoformat()
        application["status"] = "pending"
        data["applications"].append(application)
        _save(data)
        return application


def get_applications(job_id: str | None = None, user_id: str | None = None) -> list:
    """Optionally filter by job_id or by the submitting user_id."""
    apps = _load()["applications"]
    if job_id:
        apps = [a for a in apps if a.get("job_id") == job_id]
    if user_id:
        apps = [a for a in apps if a.get("submitted_by_user_id") == user_id]
    return apps


def update_application(app_id: str, updates: dict) -> dict | None:
    with _lock:
        data = _load()
        for i, app in enumerate(data["applications"]):
            if app["id"] == app_id:
                data["applications"][i].update(updates)
                _save(data)
                return data["applications"][i]
        return None


# ─── Schedules ────────────────────────────────────────────────────────────────

def add_schedule(schedule: dict) -> dict:
    with _lock:
        data = _load()
        schedule["id"] = f"sched_{len(data['schedules']) + 1}_{int(datetime.now().timestamp())}"
        schedule["scheduled_at"] = datetime.now().isoformat()
        data["schedules"].append(schedule)
        _save(data)
        return schedule


def get_schedules(app_id: str | None = None) -> list:
    schedules = _load()["schedules"]
    if app_id:
        return [s for s in schedules if s.get("application_id") == app_id]
    return schedules


# ─── Assessments ──────────────────────────────────────────────────────────────

def add_assessment(assessment: dict) -> dict:
    with _lock:
        data = _load()
        assessment["id"] = f"assess_{len(data['assessments']) + 1}_{int(datetime.now().timestamp())}"
        assessment["assessed_at"] = datetime.now().isoformat()
        data["assessments"].append(assessment)
        _save(data)
        return assessment


def get_assessment(app_id: str) -> dict | None:
    assessments = _load()["assessments"]
    return next((a for a in assessments if a.get("application_id") == app_id), None)


# ─── HR Decisions ─────────────────────────────────────────────────────────────

def add_hr_decision(decision: dict) -> dict:
    with _lock:
        data = _load()
        decision["id"] = f"hr_{len(data['hr_decisions']) + 1}_{int(datetime.now().timestamp())}"
        decision["decided_at"] = datetime.now().isoformat()
        data["hr_decisions"].append(decision)
        _save(data)
        return decision


def get_hr_decisions() -> list:
    return _load()["hr_decisions"]
