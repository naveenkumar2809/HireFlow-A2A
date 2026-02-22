"""
Flask Orchestration API
Port: 5000

Central REST API that:
- Provides CRUD endpoints for jobs, applications, schedules, assessments, HR decisions
- Acts as the A2A client, calling each agent via the A2A protocol
- Handles file uploads (resumes) and base64 PDF processing
- Role-based access: admin and applicant users
- Used by the Streamlit UI as its backend
"""

import base64
import io
import json
import os
import sys
import uuid
import threading
from datetime import datetime, timedelta
from functools import wraps

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
import httpx

from shared import data_store

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "a2a-hiring-secret-key-2026")
CORS(app, supports_credentials=True)

# Agent URLs
AGENT_URLS = {
    "job_posting": os.getenv("JOB_POSTING_AGENT_URL", "http://localhost:8001"),
    "filtration": os.getenv("FILTRATION_AGENT_URL", "http://localhost:8002"),
    "scheduling": os.getenv("SCHEDULING_AGENT_URL", "http://localhost:8003"),
    "interview": os.getenv("INTERVIEW_AGENT_URL", "http://localhost:8004"),
    "hr": os.getenv("HR_AGENT_URL", "http://localhost:8005"),
}

# ─── Simple In-Memory Token Store ─────────────────────────────────────────────
# Maps token -> {user_id, role, name, email, expires_at}
_TOKEN_STORE: dict = {}
_TOKEN_LOCK = threading.Lock()
TOKEN_TTL_HOURS = 24


def _issue_token(user: dict) -> str:
    token = str(uuid.uuid4())
    with _TOKEN_LOCK:
        _TOKEN_STORE[token] = {
            "user_id": user["id"],
            "role": user["role"],
            "name": user["name"],
            "email": user["email"],
            "expires_at": (datetime.utcnow() + timedelta(hours=TOKEN_TTL_HOURS)).isoformat(),
        }
    return token


def _validate_token(token: str) -> dict | None:
    with _TOKEN_LOCK:
        info = _TOKEN_STORE.get(token)
    if not info:
        return None
    if datetime.utcnow() > datetime.fromisoformat(info["expires_at"]):
        with _TOKEN_LOCK:
            _TOKEN_STORE.pop(token, None)
        return None
    return info


def _get_token_from_request() -> str | None:
    # Accept token from Authorization header OR query param
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return request.args.get("token") or (request.get_json(silent=True) or {}).get("_token")


# ─── Auth Decorators ───────────────────────────────────────────────────────────

def login_required(f):
    """Any authenticated user (admin or applicant)."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _get_token_from_request()
        if not token:
            return jsonify({"error": "Authentication required. Please login."}), 401
        user_info = _validate_token(token)
        if not user_info:
            return jsonify({"error": "Invalid or expired token. Please login again."}), 401
        request.current_user = user_info
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    """Only admin users."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _get_token_from_request()
        if not token:
            return jsonify({"error": "Authentication required."}), 401
        user_info = _validate_token(token)
        if not user_info:
            return jsonify({"error": "Invalid or expired token."}), 401
        if user_info.get("role") != "admin":
            return jsonify({"error": "Admin privileges required for this action."}), 403
        request.current_user = user_info
        return f(*args, **kwargs)
    return decorated


def applicant_required(f):
    """Only applicant users."""
    @wraps(f)
    def decorated(*args, **kwargs):
        token = _get_token_from_request()
        if not token:
            return jsonify({"error": "Authentication required."}), 401
        user_info = _validate_token(token)
        if not user_info:
            return jsonify({"error": "Invalid or expired token."}), 401
        if user_info.get("role") != "applicant":
            return jsonify({"error": "This action is for applicants only."}), 403
        request.current_user = user_info
        return f(*args, **kwargs)
    return decorated


# ─── A2A Client Helper ─────────────────────────────────────────────────────────

def call_agent_a2a(agent_url: str, message_text: str, timeout: int = 120) -> str:
    """
    Send a message to an A2A agent using the A2A protocol (JSON-RPC over HTTP).
    Returns the agent's text response.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "message/send",
        "id": str(uuid.uuid4()),
        "params": {
            "message": {
                "role": "user",
                "parts": [
                    {
                        "kind": "text",
                        "text": message_text,
                    }
                ],
                "messageId": str(uuid.uuid4()),
            }
        },
    }

    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(
                f"{agent_url}/",
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            response.raise_for_status()
            data = response.json()

            # Extract text from result
            result = data.get("result", {})
            if isinstance(result, dict):
                # Task response
                artifacts = result.get("artifacts", [])
                if artifacts:
                    parts = artifacts[0].get("parts", [])
                    if parts:
                        return parts[0].get("text", str(result))
                # Message response
                parts = result.get("parts", [])
                if parts:
                    return parts[0].get("text", str(result))
                # Status message
                status = result.get("status", {})
                message = status.get("message", {})
                if message:
                    msg_parts = message.get("parts", [])
                    if msg_parts:
                        return msg_parts[0].get("text", str(result))
            return str(result)

    except httpx.ConnectError:
        return f"ERROR: Agent at {agent_url} is not running. Please start all agents first."
    except Exception as e:
        return f"ERROR: {str(e)}"


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes."""
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
            text = ""
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
        return text
    except Exception as e:
        return f"Could not extract PDF: {str(e)}"


# ─── Auth Endpoints ────────────────────────────────────────────────────────────

@app.route("/auth/register", methods=["POST"])
def auth_register():
    """Register a new user. Role defaults to 'applicant'."""
    body = request.get_json() or {}
    email = body.get("email", "").strip()
    password = body.get("password", "")
    name = body.get("name", "").strip()
    role = body.get("role", "applicant")  # default applicant; admin must be set explicitly

    if not email or not password or not name:
        return jsonify({"error": "email, password, and name are required"}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters"}), 400

    try:
        user = data_store.register_user(email, password, name, role)
        token = _issue_token(user)
        return jsonify({"message": "Registered successfully", "token": token, "user": user}), 201
    except ValueError as e:
        return jsonify({"error": str(e)}), 409


@app.route("/auth/login", methods=["POST"])
def auth_login():
    """Login with email + password. Returns a bearer token."""
    body = request.get_json() or {}
    email = body.get("email", "")
    password = body.get("password", "")

    if not email or not password:
        return jsonify({"error": "email and password are required"}), 400

    user = data_store.authenticate_user(email, password)
    if not user:
        return jsonify({"error": "Invalid email or password"}), 401

    token = _issue_token(user)
    return jsonify({"message": "Login successful", "token": token, "user": user})


@app.route("/auth/logout", methods=["POST"])
@login_required
def auth_logout():
    """Invalidate the current token."""
    token = _get_token_from_request()
    with _TOKEN_LOCK:
        _TOKEN_STORE.pop(token, None)
    return jsonify({"message": "Logged out successfully"})


@app.route("/auth/me", methods=["GET"])
@login_required
def auth_me():
    """Get the current authenticated user's info."""
    return jsonify({"user": request.current_user})


# ─── User Management (Admin Only) ─────────────────────────────────────────────

@app.route("/users", methods=["GET"])
@admin_required
def list_users():
    """Admin: list all registered users."""
    users = data_store.get_users()
    return jsonify({"users": users, "count": len(users)})


@app.route("/users/<user_id>", methods=["GET"])
@admin_required
def get_user(user_id):
    """Admin: get a specific user."""
    user = data_store.get_user_by_id(user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify(user)


@app.route("/users/<user_id>", methods=["PATCH"])
@admin_required
def update_user(user_id):
    """Admin: update user fields (name, role, is_active)."""
    body = request.get_json() or {}
    updated = data_store.update_user(user_id, body)
    if not updated:
        return jsonify({"error": "User not found"}), 404
    return jsonify({"message": "User updated", "user": updated})


@app.route("/users/<user_id>/deactivate", methods=["POST"])
@admin_required
def deactivate_user(user_id):
    """Admin: deactivate (soft-delete) a user."""
    if user_id == request.current_user["user_id"]:
        return jsonify({"error": "Cannot deactivate yourself"}), 400
    ok = data_store.deactivate_user(user_id)
    if not ok:
        return jsonify({"error": "User not found"}), 404
    return jsonify({"message": "User deactivated"})


# ─── Health Check ──────────────────────────────────────────────────────────────

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "A2A Hiring System Flask API"})


@app.route("/agents/status", methods=["GET"])
@login_required
def agents_status():
    """Check which agents are online — all pinged in parallel (fast)."""
    statuses = {}
    lock = threading.Lock()

    def _ping(name, url):
        try:
            with httpx.Client(timeout=3) as client:
                resp = client.get(f"{url}/.well-known/agent.json")
                result = {"status": "online", "url": url, "code": resp.status_code}
        except Exception as e:
            result = {"status": "offline", "url": url, "error": str(e)[:80]}
        with lock:
            statuses[name] = result

    threads = [
        threading.Thread(target=_ping, args=(name, url))
        for name, url in AGENT_URLS.items()
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=4)   # max 4s to wait for all threads

    return jsonify(statuses)


# ─── Job Posting Endpoints ─────────────────────────────────────────────────────

@app.route("/jobs", methods=["GET"])
@login_required
def get_jobs():
    """Get all job postings."""
    jobs = data_store.get_jobs()
    return jsonify({"jobs": jobs, "count": len(jobs)})


@app.route("/jobs/<job_id>", methods=["GET"])
def get_job(job_id):
    """Get a specific job posting."""
    job = data_store.get_job(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.route("/jobs/post", methods=["POST"])
@admin_required
def post_job():
    """Post a new job by sending a prompt to the Job Posting Agent via A2A."""
    body = request.get_json()
    prompt = body.get("prompt", "")

    if not prompt:
        return jsonify({"error": "prompt is required"}), 400

    # Call Job Posting Agent via A2A protocol
    response = call_agent_a2a(AGENT_URLS["job_posting"], prompt, timeout=60)

    # Fetch the latest job from store (it was added by the agent)
    jobs = data_store.get_jobs()
    latest_job = jobs[-1] if jobs else None

    return jsonify({
        "agent_response": response,
        "job": latest_job,
    })


# ─── Application / Filtration Endpoints ───────────────────────────────────────

@app.route("/applications", methods=["GET"])
@login_required
def get_applications():
    """
    Get applications.
    Admin sees all; applicant sees only their own submissions.
    """
    job_id = request.args.get("job_id")
    user_info = request.current_user
    if user_info["role"] == "admin":
        applications = data_store.get_applications(job_id)
    else:
        # Applicants only see their own applications
        applications = data_store.get_applications(
            job_id=job_id, user_id=user_info["user_id"]
        )
    return jsonify({"applications": applications, "count": len(applications)})


@app.route("/applications/apply", methods=["POST"])
@login_required
def apply_for_job():
    """
    Apply for a job with resume upload.
    Accepts multipart form with: job_id, resume (file), candidate_email
    OR JSON with: job_id, resume_text, candidate_email
    """
    resume_text = ""
    candidate_email = ""
    job_id = ""

    if request.content_type and "multipart" in request.content_type:
        # File upload
        job_id = request.form.get("job_id", "")
        candidate_email = request.form.get("candidate_email", "")

        if "resume" in request.files:
            resume_file = request.files["resume"]
            file_bytes = resume_file.read()

            if resume_file.filename.lower().endswith(".pdf"):
                resume_text = extract_text_from_pdf(file_bytes)
            else:
                # Plain text file
                resume_text = file_bytes.decode("utf-8", errors="ignore")
    else:
        body = request.get_json() or {}
        job_id = body.get("job_id", "")
        resume_text = body.get("resume_text", "")
        candidate_email = body.get("candidate_email", "")

    if not job_id or not resume_text:
        return jsonify({"error": "job_id and resume (file or text) are required"}), 400

    # Tag application with submitting user's ID
    user_info = request.current_user

    # Call Filtration Agent via A2A protocol
    message = json.dumps({
        "job_id": job_id,
        "resume_text": resume_text,
        "candidate_email": candidate_email,
        "submitted_by_user_id": user_info["user_id"],
    })

    response = call_agent_a2a(AGENT_URLS["filtration"], message, timeout=120)

    # Get the latest application from store
    apps = data_store.get_applications(job_id)
    latest_app = apps[-1] if apps else None

    return jsonify({
        "agent_response": response,
        "application": latest_app,
    })


# ─── Scheduling Endpoints ──────────────────────────────────────────────────────

@app.route("/schedule/invite", methods=["POST"])
@admin_required
def send_interview_invite():
    """Send interview invite to a shortlisted candidate."""
    body = request.get_json() or {}
    application_id = body.get("application_id", "")

    if not application_id:
        return jsonify({"error": "application_id is required"}), 400

    message = json.dumps({
        "action": "send_invite",
        "application_id": application_id,
    })

    response = call_agent_a2a(AGENT_URLS["scheduling"], message, timeout=60)
    return jsonify({"agent_response": response})


@app.route("/schedule/confirm", methods=["POST"])
@login_required
def confirm_interview():
    """Confirm an interview slot."""
    body = request.get_json() or {}
    application_id = body.get("application_id", "")
    selected_slot = body.get("selected_slot", "")

    if not application_id or not selected_slot:
        return jsonify({"error": "application_id and selected_slot are required"}), 400

    message = json.dumps({
        "action": "confirm_schedule",
        "application_id": application_id,
        "selected_slot": selected_slot,
    })

    response = call_agent_a2a(AGENT_URLS["scheduling"], message, timeout=60)

    schedules = data_store.get_schedules(application_id)
    latest_schedule = schedules[-1] if schedules else None

    return jsonify({
        "agent_response": response,
        "schedule": latest_schedule,
    })


@app.route("/schedules", methods=["GET"])
@login_required
def get_schedules():
    """Get all schedules."""
    schedules = data_store.get_schedules()
    return jsonify({"schedules": schedules, "count": len(schedules)})


# ─── Interview Endpoints ───────────────────────────────────────────────────────

@app.route("/interview/questions", methods=["POST"])
@login_required
def get_interview_questions():
    """Get interview questions for a scheduled candidate."""
    body = request.get_json() or {}
    application_id = body.get("application_id", "")

    if not application_id:
        return jsonify({"error": "application_id is required"}), 400

    message = json.dumps({
        "action": "get_questions",
        "application_id": application_id,
    })

    response = call_agent_a2a(AGENT_URLS["interview"], message, timeout=60)

    # Try to extract questions from response
    questions = []
    apps = data_store.get_applications()
    app = next((a for a in apps if a["id"] == application_id), None)
    if app:
        questions = app.get("interview_questions", [])

    return jsonify({
        "agent_response": response,
        "questions": questions,
        "application_id": application_id,
    })


@app.route("/interview/submit", methods=["POST"])
@login_required
def submit_interview_answers():
    """Submit interview answers and get assessment."""
    body = request.get_json() or {}
    application_id = body.get("application_id", "")
    answers = body.get("answers", [])

    if not application_id or not answers:
        return jsonify({"error": "application_id and answers are required"}), 400

    message = json.dumps({
        "action": "submit_answers",
        "application_id": application_id,
        "answers": answers,
    })

    response = call_agent_a2a(AGENT_URLS["interview"], message, timeout=120)

    assessment = data_store.get_assessment(application_id)

    return jsonify({
        "agent_response": response,
        "assessment": assessment,
    })


# ─── HR Decision Endpoints ─────────────────────────────────────────────────────

@app.route("/hr/decide", methods=["POST"])
@admin_required
def hr_decide():
    """Trigger HR decision for a completed interview."""
    body = request.get_json() or {}
    application_id = body.get("application_id", "")

    if not application_id:
        return jsonify({"error": "application_id is required"}), 400

    message = json.dumps({"application_id": application_id})

    response = call_agent_a2a(AGENT_URLS["hr"], message, timeout=90)

    decisions = data_store.get_hr_decisions()
    latest = next(
        (d for d in reversed(decisions) if d.get("application_id") == application_id),
        None
    )

    return jsonify({
        "agent_response": response,
        "hr_decision": latest,
    })


@app.route("/hr/decisions", methods=["GET"])
@admin_required
def get_hr_decisions():
    """Get all HR decisions."""
    decisions = data_store.get_hr_decisions()
    return jsonify({"decisions": decisions, "count": len(decisions)})


# ─── Dashboard Data ────────────────────────────────────────────────────────────

@app.route("/dashboard", methods=["GET"])
@login_required
def dashboard():
    """Get aggregated dashboard statistics."""
    all_data = data_store.get_all()
    jobs = all_data.get("jobs", [])
    apps = all_data.get("applications", [])
    schedules = all_data.get("schedules", [])
    assessments = all_data.get("assessments", [])
    hr_decisions = all_data.get("hr_decisions", [])

    selected = [d for d in hr_decisions if d.get("final_decision") == "SELECTED"]
    rejected = [d for d in hr_decisions if d.get("final_decision") == "REJECTED"]
    shortlisted = [a for a in apps if a.get("status") == "shortlisted"]

    return jsonify({
        "stats": {
            "total_jobs": len(jobs),
            "total_applications": len(apps),
            "shortlisted": len(shortlisted),
            "interviews_scheduled": len(schedules),
            "interviews_completed": len(assessments),
            "candidates_selected": len(selected),
            "candidates_rejected": len(rejected),
        },
        "recent_jobs": jobs[-5:][::-1],
        "recent_applications": apps[-5:][::-1],
        "recent_decisions": hr_decisions[-5:][::-1],
    })


if __name__ == "__main__":
    print("Flask Orchestration API starting on port 5000...")
    app.run(host="0.0.0.0", port=5000, debug=False)
