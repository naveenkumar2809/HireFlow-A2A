"""
Streamlit UI — AI Hiring System
Premium glassmorphism dark design with role-based access control.
Roles: admin (full access) | applicant (apply & interview only)
"""

import json
import os
import requests
import streamlit as st

# ─── Config ───────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AI Hiring System",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

API = os.getenv("FLASK_API_URL", "http://localhost:5000")

# ─── Styles ────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');

html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

/* Dark gradient background */
.stApp {
    background: linear-gradient(135deg, #0a0a1a 0%, #0d1117 40%, #0a0f1e 100%);
    min-height: 100vh;
}

/* Sidebar */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0d1117 0%, #0a0f1e 100%);
    border-right: 1px solid rgba(99,102,241,0.2);
}

/* Glass cards */
.glass-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 16px;
    padding: 24px;
    margin-bottom: 20px;
    backdrop-filter: blur(20px);
}

/* Hero header */
.hero-header {
    background: linear-gradient(135deg, rgba(99,102,241,0.15) 0%, rgba(139,92,246,0.15) 50%, rgba(236,72,153,0.1) 100%);
    border: 1px solid rgba(99,102,241,0.3);
    border-radius: 20px;
    padding: 36px 40px;
    text-align: center;
    margin-bottom: 32px;
}
.hero-header h1 {
    font-size: 2.4rem;
    font-weight: 800;
    background: linear-gradient(135deg, #a78bfa, #60a5fa, #f472b6);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 8px;
}
.hero-header p { color: rgba(255,255,255,0.55); font-size: 1rem; margin: 0; }

/* Metric cards */
.metric-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    padding: 20px;
    text-align: center;
    transition: transform 0.2s, border-color 0.2s;
}
.metric-card:hover { transform: translateY(-3px); border-color: rgba(99,102,241,0.4); }
.metric-num {
    font-size: 2.6rem;
    font-weight: 800;
    background: linear-gradient(135deg, #a78bfa, #60a5fa);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    line-height: 1;
}
.metric-label { color: rgba(255,255,255,0.5); font-size: 0.78rem; margin-top: 4px; text-transform: uppercase; letter-spacing: 0.05em; }

/* Role badge */
.role-badge-admin {
    background: linear-gradient(135deg, #7c3aed, #6d28d9);
    color: white; border-radius: 20px; padding: 4px 14px;
    font-size: 0.75rem; font-weight: 600; display: inline-block;
}
.role-badge-applicant {
    background: linear-gradient(135deg, #0891b2, #0e7490);
    color: white; border-radius: 20px; padding: 4px 14px;
    font-size: 0.75rem; font-weight: 600; display: inline-block;
}

/* Status pills */
.pill-online { background:rgba(34,197,94,0.15); color:#4ade80; border:1px solid rgba(34,197,94,0.3); border-radius:20px; padding:3px 12px; font-size:0.78rem; font-weight:600; }
.pill-offline { background:rgba(239,68,68,0.15); color:#f87171; border:1px solid rgba(239,68,68,0.3); border-radius:20px; padding:3px 12px; font-size:0.78rem; font-weight:600; }

/* Login container */
.login-container {
    max-width: 440px;
    margin: 60px auto;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(99,102,241,0.25);
    border-radius: 20px;
    padding: 44px 40px;
    backdrop-filter: blur(20px);
}

/* Section title */
.section-title {
    font-size: 1.5rem; font-weight: 700;
    color: white; margin-bottom: 4px;
}
.section-subtitle { color: rgba(255,255,255,0.45); font-size: 0.88rem; margin-bottom: 24px; }

/* Info box */
.info-box {
    background: rgba(99,102,241,0.1);
    border: 1px solid rgba(99,102,241,0.25);
    border-radius: 10px; padding: 14px 18px;
    color: rgba(255,255,255,0.75); font-size: 0.86rem;
    margin-bottom: 16px;
}
.warn-box {
    background: rgba(245,158,11,0.1);
    border: 1px solid rgba(245,158,11,0.25);
    border-radius: 10px; padding: 14px 18px;
    color: rgba(255,255,255,0.75); font-size: 0.86rem;
    margin-bottom: 16px;
}
.success-box {
    background: rgba(34,197,94,0.1);
    border: 1px solid rgba(34,197,94,0.25);
    border-radius: 10px; padding: 14px 18px;
    color: rgba(255,255,255,0.8); font-size: 0.86rem;
    margin-bottom: 16px;
}
.error-box {
    background: rgba(239,68,68,0.1);
    border: 1px solid rgba(239,68,68,0.25);
    border-radius: 10px; padding: 14px 18px;
    color: rgba(255,255,255,0.8); font-size: 0.86rem;
    margin-bottom: 16px;
}
</style>
""", unsafe_allow_html=True)


# ─── Session helpers ───────────────────────────────────────────────────────────
def is_logged_in() -> bool:
    return bool(st.session_state.get("token"))

def current_user() -> dict:
    return st.session_state.get("user", {})

def is_admin() -> bool:
    return current_user().get("role") == "admin"

def auth_headers() -> dict:
    token = st.session_state.get("token", "")
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

def api_get(path: str, params: dict = None) -> dict:
    try:
        r = requests.get(f"{API}{path}", headers=auth_headers(), params=params, timeout=10)
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def api_post(path: str, data: dict, timeout: int = 120) -> dict:
    try:
        r = requests.post(f"{API}{path}", headers=auth_headers(), json=data, timeout=timeout)
        return r.json()
    except Exception as e:
        return {"error": str(e)}


# ─── Login / Register page ─────────────────────────────────────────────────────
def page_login():
    st.markdown("""
    <div style="text-align:center; padding: 20px 0 10px;">
        <div style="font-size:3rem">🤖</div>
        <h1 style="font-size:2rem; font-weight:800;
            background:linear-gradient(135deg,#a78bfa,#60a5fa,#f472b6);
            -webkit-background-clip:text; -webkit-text-fill-color:transparent;">
            AI Hiring System
        </h1>
        <p style="color:rgba(255,255,255,0.45); margin-top:-8px;">
            Powered by A2A Protocol · LangChain · CrewAI · LangGraph · AutoGen
        </p>
    </div>
    """, unsafe_allow_html=True)

    tab_login, tab_register = st.tabs(["🔑 Login", "✨ Register"])

    # ── Login Tab ──────────────────────────────────
    with tab_login:
        st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
        st.markdown("""
        <div class="info-box">
            <strong>Default accounts:</strong><br>
            Admin &nbsp;&nbsp;&nbsp;: admin@hiresystem.ai &nbsp;/ admin123<br>
            Applicant : applicant@example.com / applicant123
        </div>
        """, unsafe_allow_html=True)

        with st.form("login_form"):
            email    = st.text_input("Email", placeholder="your@email.com")
            password = st.text_input("Password", type="password", placeholder="••••••••")
            submitted = st.form_submit_button("Login", use_container_width=True, type="primary")

        if submitted:
            if not email or not password:
                st.error("Please enter email and password.")
            else:
                with st.spinner("Authenticating..."):
                    result = api_post("/auth/login", {"email": email, "password": password})
                if "error" in result:
                    st.error(f"Login failed: {result['error']}")
                else:
                    st.session_state.token = result["token"]
                    st.session_state.user  = result["user"]
                    st.success(f"Welcome back, {result['user']['name']}!")
                    st.rerun()

    # ── Register Tab ───────────────────────────────
    with tab_register:
        st.markdown('<div style="height:12px"></div>', unsafe_allow_html=True)
        with st.form("register_form"):
            reg_name     = st.text_input("Full Name", placeholder="Jane Smith")
            reg_email    = st.text_input("Email", placeholder="jane@example.com")
            reg_password = st.text_input("Password (min 6 chars)", type="password")
            reg_role     = st.selectbox("Account Type", ["applicant", "admin"],
                                        help="Admin: manage jobs & pipeline | Applicant: apply & interview")
            reg_submit   = st.form_submit_button("Create Account", use_container_width=True, type="primary")

        if reg_submit:
            if not reg_name or not reg_email or not reg_password:
                st.error("All fields are required.")
            elif len(reg_password) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                with st.spinner("Creating account..."):
                    result = api_post("/auth/register", {
                        "name": reg_name, "email": reg_email,
                        "password": reg_password, "role": reg_role,
                    })
                if "error" in result:
                    st.error(f"Registration failed: {result['error']}")
                else:
                    st.session_state.token = result["token"]
                    st.session_state.user  = result["user"]
                    st.success(f"Account created! Welcome, {result['user']['name']}!")
                    st.rerun()


# ─── Sidebar ───────────────────────────────────────────────────────────────────
def render_sidebar():
    with st.sidebar:
        user = current_user()
        role = user.get("role", "")

        # User info
        badge_cls = "role-badge-admin" if role == "admin" else "role-badge-applicant"
        st.markdown(f"""
        <div style="padding: 16px 0 8px;">
            <div style="font-size:0.75rem; color:rgba(255,255,255,0.4); text-transform:uppercase; letter-spacing:0.08em;">Logged in as</div>
            <div style="font-size:1rem; font-weight:600; color:white; margin: 4px 0;">{user.get('name','')}</div>
            <div style="font-size:0.78rem; color:rgba(255,255,255,0.45); margin-bottom:8px;">{user.get('email','')}</div>
            <span class="{badge_cls}">{role.upper()}</span>
        </div>
        <hr style="border:none; border-top:1px solid rgba(255,255,255,0.08); margin: 12px 0;">
        """, unsafe_allow_html=True)

        # Navigation — role-gated
        st.markdown("**Navigation**")

        if role == "admin":
            pages = [
                "📊 Dashboard",
                "📋 Post a Job",
                "📁 View Jobs",
                "📂 All Applications",
                "📅 Interview Scheduling",
                "🧠 AI Interview",
                "✅ HR Decision",
                "👥 User Management",
                "⚙️ Agent Status",
            ]
        else:  # applicant
            pages = [
                "📋 Browse Jobs",
                "📤 Apply for Job",
                "📁 My Applications",
                "🧠 My Interview",
            ]

        page = st.selectbox("Go to", pages, label_visibility="collapsed")

        st.markdown('<hr style="border:none; border-top:1px solid rgba(255,255,255,0.08); margin: 16px 0;">', unsafe_allow_html=True)
        if st.button("🚪 Logout", use_container_width=True):
            api_post("/auth/logout", {})
            for key in ["token", "user"]:
                st.session_state.pop(key, None)
            st.rerun()

    return page


# ─── Pages ─────────────────────────────────────────────────────────────────────

# ── Admin: Dashboard ──────────────────────────────────────────────────────────
def page_dashboard():
    st.markdown("""
    <div class="hero-header">
        <h1>Next-Gen AI Hiring System</h1>
        <p>End-to-end AI pipeline powered by LangChain · CrewAI · LangGraph · AutoGen via A2A Protocol</p>
    </div>
    """, unsafe_allow_html=True)

    data = api_get("/dashboard")
    if "error" in data:
        st.error(f"Could not load dashboard: {data['error']}")
        return

    stats = data.get("stats", {})
    cols = st.columns(7)
    metrics = [
        ("Total Jobs",     stats.get("total_jobs", 0),            "📋"),
        ("Applications",   stats.get("total_applications", 0),    "📤"),
        ("Shortlisted",    stats.get("shortlisted", 0),           "⭐"),
        ("Scheduled",      stats.get("interviews_scheduled", 0),  "📅"),
        ("Interviewed",    stats.get("interviews_completed", 0),  "🧠"),
        ("Selected",       stats.get("candidates_selected", 0),   "✅"),
        ("Rejected",       stats.get("candidates_rejected", 0),   "❌"),
    ]
    for col, (label, value, icon) in zip(cols, metrics):
        with col:
            st.markdown(f"""
            <div class="metric-card">
                <div style="font-size:1.5rem">{icon}</div>
                <div class="metric-num">{value}</div>
                <div class="metric-label">{label}</div>
            </div>""", unsafe_allow_html=True)

    # Pipeline flow
    st.markdown('<div style="height:24px"></div>', unsafe_allow_html=True)
    st.markdown("""
    <div class="glass-card">
        <div style="font-size:0.75rem; color:rgba(255,255,255,0.4); text-transform:uppercase; letter-spacing:0.08em; margin-bottom:16px;">AI Pipeline Flow</div>
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
            <div style="background:rgba(99,102,241,0.2);border:1px solid rgba(99,102,241,0.4);border-radius:10px;padding:10px 18px;text-align:center;">
                <div style="font-size:0.7rem;color:#a78bfa;text-transform:uppercase;font-weight:600;">Agent 1</div>
                <div style="color:white;font-weight:600;font-size:0.9rem;">Job Posting</div>
                <div style="font-size:0.7rem;color:rgba(255,255,255,0.4);">LangChain :8001</div>
            </div>
            <span style="color:rgba(99,102,241,0.6);font-size:1.2rem;">→</span>
            <div style="background:rgba(139,92,246,0.2);border:1px solid rgba(139,92,246,0.4);border-radius:10px;padding:10px 18px;text-align:center;">
                <div style="font-size:0.7rem;color:#c4b5fd;text-transform:uppercase;font-weight:600;">Agent 2</div>
                <div style="color:white;font-weight:600;font-size:0.9rem;">Filtration</div>
                <div style="font-size:0.7rem;color:rgba(255,255,255,0.4);">CrewAI :8002</div>
            </div>
            <span style="color:rgba(99,102,241,0.6);font-size:1.2rem;">→</span>
            <div style="background:rgba(59,130,246,0.2);border:1px solid rgba(59,130,246,0.4);border-radius:10px;padding:10px 18px;text-align:center;">
                <div style="font-size:0.7rem;color:#93c5fd;text-transform:uppercase;font-weight:600;">Agent 3</div>
                <div style="color:white;font-weight:600;font-size:0.9rem;">Scheduling</div>
                <div style="font-size:0.7rem;color:rgba(255,255,255,0.4);">LangGraph :8003</div>
            </div>
            <span style="color:rgba(99,102,241,0.6);font-size:1.2rem;">→</span>
            <div style="background:rgba(16,185,129,0.2);border:1px solid rgba(16,185,129,0.4);border-radius:10px;padding:10px 18px;text-align:center;">
                <div style="font-size:0.7rem;color:#6ee7b7;text-transform:uppercase;font-weight:600;">Agent 4</div>
                <div style="color:white;font-weight:600;font-size:0.9rem;">Interview</div>
                <div style="font-size:0.7rem;color:rgba(255,255,255,0.4);">AutoGen :8004</div>
            </div>
            <span style="color:rgba(99,102,241,0.6);font-size:1.2rem;">→</span>
            <div style="background:rgba(236,72,153,0.2);border:1px solid rgba(236,72,153,0.4);border-radius:10px;padding:10px 18px;text-align:center;">
                <div style="font-size:0.7rem;color:#f9a8d4;text-transform:uppercase;font-weight:600;">Agent 5</div>
                <div style="color:white;font-weight:600;font-size:0.9rem;">HR Decision</div>
                <div style="font-size:0.7rem;color:rgba(255,255,255,0.4);">LangChain :8005</div>
            </div>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # Recent columns
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Recent Jobs**")
        for job in data.get("recent_jobs", []):
            st.markdown(f"""<div class="glass-card" style="padding:14px 18px; margin-bottom:8px;">
                <div style="color:white;font-weight:600">{job.get('title','')}</div>
                <div style="color:rgba(255,255,255,0.45);font-size:0.8rem">{job.get('department','')} · {job.get('location','')}</div>
            </div>""", unsafe_allow_html=True)

    with col2:
        st.markdown("**Recent Applications**")
        for app in data.get("recent_applications", []):
            rec = app.get("evaluation", {}).get("recommendation", "PENDING")
            color = "#4ade80" if rec == "SHORTLISTED" else "#f87171" if rec == "REJECTED" else "#fbbf24"
            st.markdown(f"""<div class="glass-card" style="padding:14px 18px; margin-bottom:8px;">
                <div style="color:white;font-weight:600">{app.get('candidate_name','Unknown')}</div>
                <div style="color:{color};font-size:0.8rem;font-weight:600">{rec}</div>
            </div>""", unsafe_allow_html=True)


# ── Admin: Post a Job ──────────────────────────────────────────────────────────
def page_post_job():
    st.markdown('<div class="section-title">📋 Post a Job</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">AI-powered job description generation via LangChain Agent</div>', unsafe_allow_html=True)

    prompt = st.text_area(
        "Describe the role",
        placeholder="e.g. Post a senior Python developer role for our AI/ML team. Requires 5+ years, LangChain, FastAPI, salary $120k-$160k, remote.",
        height=130
    )

    if st.button("🚀 Generate & Post Job", type="primary", use_container_width=True):
        if not prompt.strip():
            st.warning("Please enter a job description prompt.")
        else:
            with st.spinner("Agent 1 (LangChain) generating job description..."):
                result = api_post("/jobs/post", {"prompt": prompt}, timeout=90)

            if "error" in result:
                st.error(result["error"])
            else:
                job = result.get("job")
                if job:
                    st.success(f"Job posted: **{job.get('title')}**")
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Department", job.get("department", "N/A"))
                    c2.metric("Location", job.get("location", "N/A"))
                    c3.metric("Salary", job.get("salary_range", "N/A"))
                    with st.expander("Full Job Description"):
                        st.json(job)
                else:
                    st.warning(f"Job agent response: {result.get('agent_response','')[:400]}")


# ── Admin/Applicant: View Jobs ─────────────────────────────────────────────────
def page_view_jobs(admin_mode=True):
    title = "📁 View Jobs" if admin_mode else "📋 Browse Jobs"
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)

    data = api_get("/jobs")
    if "error" in data:
        st.error(data["error"]); return

    jobs = data.get("jobs", [])
    if not jobs:
        st.markdown('<div class="info-box">No jobs posted yet.</div>', unsafe_allow_html=True)
        return

    st.markdown(f"**{len(jobs)} open position(s)**")
    for job in reversed(jobs):
        with st.expander(f"🔷 {job.get('title', 'Untitled')} — {job.get('department', '')}"):
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**Location:** {job.get('location', 'N/A')}")
            c2.markdown(f"**Salary:** {job.get('salary_range', 'N/A')}")
            c3.markdown(f"**Experience:** {job.get('experience_required', 'N/A')}")
            st.markdown(f"**About:** {job.get('about_role', '')}")
            skills = job.get("required_skills", [])
            if skills:
                st.markdown("**Required Skills:** " + " · ".join(f"`{s}`" for s in skills))
            st.caption(f"Job ID: {job.get('id')}  |  Posted: {job.get('posted_at','')[:10]}")


# ── Admin: All Applications ────────────────────────────────────────────────────
def page_all_applications():
    st.markdown('<div class="section-title">📂 All Applications</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">All candidates filtered by Filtration Agent (CrewAI)</div>', unsafe_allow_html=True)

    data = api_get("/applications")
    if "error" in data:
        st.error(data["error"]); return

    apps = data.get("applications", [])
    if not apps:
        st.markdown('<div class="info-box">No applications yet.</div>', unsafe_allow_html=True)
        return

    st.markdown(f"**{len(apps)} application(s) total**")
    for app in reversed(apps):
        ev  = app.get("evaluation", {})
        rec = ev.get("recommendation", "PENDING")
        score = ev.get("match_score", 0)
        color = "#4ade80" if rec == "SHORTLISTED" else "#f87171" if rec == "REJECTED" else "#fbbf24"
        with st.expander(f"{app.get('candidate_name','Unknown')} — {rec} ({score}%)"):
            c1, c2 = st.columns(2)
            c1.markdown(f"**App ID:** `{app.get('id')}`")
            c2.markdown(f"**Job ID:** `{app.get('job_id')}`")
            st.markdown(f"**Email:** {app.get('candidate_email','N/A')}")
            st.markdown(f"**Match Score:** <span style='color:{color};font-weight:700'>{score}%</span>", unsafe_allow_html=True)
            st.markdown(f"**Status:** {app.get('status','N/A')}")
            matched = ev.get("matched_skills", [])
            if matched:
                st.markdown("**Matched Skills:** " + " · ".join(f"`{s}`" for s in matched[:6]))


# ── Admin: Interview Scheduling ────────────────────────────────────────────────
def page_scheduling():
    st.markdown('<div class="section-title">📅 Interview Scheduling</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">LangGraph Agent · Send invitations & confirm slots</div>', unsafe_allow_html=True)

    data = api_get("/applications")
    apps = data.get("applications", []) if "error" not in data else []
    shortlisted = [a for a in apps if a.get("evaluation", {}).get("recommendation") == "SHORTLISTED"]

    if not shortlisted:
        st.markdown('<div class="warn-box">No shortlisted candidates yet. Run filtration first.</div>', unsafe_allow_html=True)
        return

    options = {f"{a.get('candidate_name','?')} ({a.get('id')})": a["id"] for a in shortlisted}
    selected_label = st.selectbox("Select Candidate", list(options.keys()))
    app_id = options[selected_label]

    col1, col2 = st.columns(2)
    with col1:
        if st.button("📧 Send Interview Invite", type="primary", use_container_width=True):
            with st.spinner("Scheduling Agent sending invite..."):
                result = api_post("/schedule/invite", {"application_id": app_id}, timeout=60)
            resp = result.get("agent_response", "")
            if "ERROR" in resp:
                st.error(resp)
            else:
                st.success("Invite sent!")
                st.info(resp[:500])

    with col2:
        slot = st.text_input("Confirm Slot", placeholder="Option 1: Day 2 at 10:00 AM")
        if st.button("✅ Confirm Slot", use_container_width=True):
            if not slot:
                st.warning("Enter a slot to confirm.")
            else:
                with st.spinner("Confirming..."):
                    result = api_post("/schedule/confirm", {"application_id": app_id, "selected_slot": slot}, timeout=60)
                sched = result.get("schedule")
                if sched:
                    st.success(f"Confirmed: {sched.get('selected_slot','')}")
                else:
                    st.info(result.get("agent_response", "")[:400])


# ── AI Interview (Admin view or Applicant's own) ───────────────────────────────
def page_interview(admin_mode=True):
    title = "🧠 AI Interview" if admin_mode else "🧠 My Interview"
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">AutoGen-pattern · Multi-turn interview simulation</div>', unsafe_allow_html=True)

    if admin_mode:
        data = api_get("/applications")
        apps = data.get("applications", []) if "error" not in data else []
        if not apps:
            st.info("No applications yet."); return
        options = {f"{a.get('candidate_name','?')} ({a.get('id')})": a["id"] for a in apps}
    else:
        user_id = current_user().get("id", "")
        data = api_get("/applications", params={"user_id": user_id})
        apps = data.get("applications", []) if "error" not in data else []
        if not apps:
            st.info("You have no applications yet."); return
        options = {f"{a.get('job_id','?')} ({a.get('id')})": a["id"] for a in apps}

    selected_label = st.selectbox("Select Application", list(options.keys()))
    app_id = options[selected_label]

    # Get questions
    if st.button("🎯 Get Interview Questions", type="primary", use_container_width=True):
        with st.spinner("Interview Agent generating questions..."):
            result = api_post("/interview/questions", {"application_id": app_id}, timeout=90)
        questions = result.get("questions", [])
        if questions:
            st.session_state["interview_questions"] = questions
            st.session_state["interview_app_id"] = app_id
            st.success(f"{len(questions)} questions generated!")
        else:
            st.info(result.get("agent_response", "")[:400])

    # Show questions & answer form
    questions = st.session_state.get("interview_questions", [])
    if questions and st.session_state.get("interview_app_id") == app_id:
        st.markdown("**Answer the Following Questions:**")
        answers = []
        with st.form("interview_form"):
            for i, q in enumerate(questions, 1):
                st.markdown(f"**Q{i}.** {q}")
                ans = st.text_area(f"Your answer", key=f"ans_{i}", height=100, label_visibility="collapsed")
                answers.append(ans)
            submitted = st.form_submit_button("📤 Submit All Answers", type="primary", use_container_width=True)

        if submitted:
            if any(not a.strip() for a in answers):
                st.warning("Please answer all questions.")
            else:
                with st.spinner("Evaluating answers... (this may take 60-90s)"):
                    result = api_post("/interview/submit", {"application_id": app_id, "answers": answers}, timeout=180)
                assessment = result.get("assessment", {})
                if assessment:
                    a = assessment.get("assessment", {})
                    st.success("Interview assessment complete!")
                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Overall", f"{a.get('overall_score',0)}/100")
                    c2.metric("Technical", f"{a.get('technical_score',0)}/100")
                    c3.metric("Communication", f"{a.get('communication_score',0)}/100")
                    c4.metric("Problem Solving", f"{a.get('problem_solving_score',0)}/100")
                    st.markdown(f"**Recommendation:** `{a.get('recommendation','N/A')}`")
                    if a.get("strengths"):
                        st.markdown("**Strengths:** " + " · ".join(a["strengths"]))
                    if a.get("areas_for_improvement"):
                        st.markdown("**Areas to Improve:** " + " · ".join(a["areas_for_improvement"]))
                else:
                    st.info(result.get("agent_response", "")[:500])


# ── Admin: HR Decision ─────────────────────────────────────────────────────────
def page_hr_decision():
    st.markdown('<div class="section-title">✅ HR Decision</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">LangChain Agent · Final hire/reject decision + email</div>', unsafe_allow_html=True)

    data = api_get("/applications")
    apps = data.get("applications", []) if "error" not in data else []
    assessed = [a for a in apps if a.get("status") in ("interview_completed", "shortlisted") or
                bool(a.get("interview_questions"))]

    if not assessed:
        st.markdown('<div class="warn-box">No interviewed candidates yet.</div>', unsafe_allow_html=True)
        return

    options = {f"{a.get('candidate_name','?')} ({a.get('id')})": a["id"] for a in assessed}
    selected_label = st.selectbox("Select Candidate", list(options.keys()))
    app_id = options[selected_label]

    if st.button("🏆 Make HR Decision", type="primary", use_container_width=True):
        with st.spinner("HR Decision Agent analyzing..."):
            result = api_post("/hr/decide", {"application_id": app_id}, timeout=120)
        hr = result.get("hr_decision", {})
        if hr:
            decision = hr.get("final_decision", "N/A")
            color = "#4ade80" if decision == "SELECTED" else "#f87171"
            st.markdown(f"""
            <div class="glass-card" style="border-color:rgba(255,255,255,0.15);">
                <div style="font-size:2rem;font-weight:800;color:{color}">{decision}</div>
                <div style="color:rgba(255,255,255,0.6);margin-top:8px">{hr.get('reasoning','')[:300]}</div>
                <div style="margin-top:12px;color:rgba(255,255,255,0.45);font-size:0.82rem">
                    Email: {hr.get('email_subject','N/A')} · Sent: {hr.get('email_sent',False)}
                </div>
            </div>
            """, unsafe_allow_html=True)
        else:
            st.info(result.get("agent_response", "")[:400])


# ── Admin: User Management ─────────────────────────────────────────────────────
def page_user_management():
    st.markdown('<div class="section-title">👥 User Management</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">Admin-only · View and manage all system users</div>', unsafe_allow_html=True)

    data = api_get("/users")
    if "error" in data:
        st.error(data["error"]); return

    users = data.get("users", [])
    st.markdown(f"**{len(users)} registered user(s)**")

    for user in users:
        role   = user.get("role", "")
        active = user.get("is_active", True)
        badge  = "role-badge-admin" if role == "admin" else "role-badge-applicant"
        status_color = "#4ade80" if active else "#f87171"

        with st.expander(f"{'🟢' if active else '🔴'} {user.get('name','')} — {user.get('email','')}"):
            c1, c2, c3 = st.columns(3)
            c1.markdown(f"**User ID:** `{user.get('id','')}`")
            c2.markdown(f"**Role:** `{role}`")
            c3.markdown(f"**Status:** {'Active' if active else 'Deactivated'}")
            st.markdown(f"**Created:** {user.get('created_at','')[:10]}")

            # Don't allow deactivating yourself
            my_id = current_user().get("id", "")
            if user.get("id") != my_id and active:
                if st.button(f"🚫 Deactivate", key=f"deact_{user['id']}"):
                    result = api_post(f"/users/{user['id']}/deactivate", {})
                    if "error" in result:
                        st.error(result["error"])
                    else:
                        st.success("User deactivated.")
                        st.rerun()

    # Add new user form
    st.markdown("---")
    st.markdown("**Add New User**")
    with st.form("add_user_form"):
        col1, col2 = st.columns(2)
        new_name  = col1.text_input("Full Name")
        new_email = col2.text_input("Email")
        new_pass  = col1.text_input("Password (min 6)", type="password")
        new_role  = col2.selectbox("Role", ["applicant", "admin"])
        if st.form_submit_button("➕ Create User", type="primary"):
            if not new_name or not new_email or not new_pass:
                st.error("All fields required.")
            else:
                result = api_post("/auth/register", {
                    "name": new_name, "email": new_email,
                    "password": new_pass, "role": new_role,
                })
                if "error" in result:
                    st.error(result["error"])
                else:
                    st.success(f"User '{new_name}' created as {new_role}.")
                    st.rerun()


# ── Applicant: Apply for Job ───────────────────────────────────────────────────
def page_apply():
    st.markdown('<div class="section-title">📤 Apply for Job</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">Resume filtration via CrewAI Filtration Agent</div>', unsafe_allow_html=True)

    jobs_data = api_get("/jobs")
    jobs = jobs_data.get("jobs", []) if "error" not in jobs_data else []
    if not jobs:
        st.markdown('<div class="warn-box">No open jobs right now. Check back soon!</div>', unsafe_allow_html=True)
        return

    job_options = {f"{j.get('title','')} ({j.get('id')})": j["id"] for j in jobs}
    selected_label = st.selectbox("Select Job", list(job_options.keys()))
    job_id = job_options[selected_label]

    email = st.text_input("Your Email", value=current_user().get("email", ""), placeholder="you@example.com")

    input_mode = st.radio("Resume Input", ["Paste Resume Text", "Upload PDF"])
    resume_text = ""

    if input_mode == "Paste Resume Text":
        resume_text = st.text_area("Paste your resume", height=250,
                                   placeholder="Name, Skills, Experience, Education...")
    else:
        uploaded = st.file_uploader("Upload Resume (PDF or TXT)", type=["pdf", "txt"])
        if uploaded:
            if uploaded.name.endswith(".pdf"):
                try:
                    import pdfplumber, io
                    with pdfplumber.open(io.BytesIO(uploaded.read())) as pdf:
                        resume_text = "\n".join(p.extract_text() or "" for p in pdf.pages)
                    st.success("PDF parsed successfully.")
                except Exception as e:
                    st.error(f"PDF parse error: {e}")
            else:
                resume_text = uploaded.read().decode("utf-8", errors="ignore")
                st.success("Text file loaded.")

    if st.button("🔍 Submit Application", type="primary", use_container_width=True):
        if not resume_text.strip():
            st.warning("Please provide your resume.")
        elif not email.strip():
            st.warning("Please enter your email.")
        else:
            with st.spinner("Filtration Agent evaluating your resume... (30-120s)"):
                result = api_post("/applications/apply", {
                    "job_id": job_id,
                    "resume_text": resume_text,
                    "candidate_email": email,
                }, timeout=180)

            if "error" in result:
                st.error(result["error"])
            else:
                app = result.get("application")
                if app:
                    ev  = app.get("evaluation", {})
                    rec = ev.get("recommendation", "N/A")
                    score = ev.get("match_score", 0)
                    if rec == "SHORTLISTED":
                        st.markdown(f'<div class="success-box">You have been <strong>SHORTLISTED</strong> with a match score of <strong>{score}%</strong>! The hiring team will contact you soon.</div>', unsafe_allow_html=True)
                    else:
                        st.markdown(f'<div class="warn-box">Your match score was <strong>{score}%</strong>. Unfortunately you were not shortlisted this time. Keep improving and try again!</div>', unsafe_allow_html=True)
                    with st.expander("View Evaluation Details"):
                        st.json(ev)
                else:
                    st.info(result.get("agent_response", "")[:400])


# ── Applicant: My Applications ─────────────────────────────────────────────────
def page_my_applications():
    st.markdown('<div class="section-title">📁 My Applications</div>', unsafe_allow_html=True)
    user_id = current_user().get("id", "")
    data = api_get("/applications")
    apps = data.get("applications", []) if "error" not in data else []

    # Filter to current user's applications
    my_apps = [a for a in apps if a.get("submitted_by_user_id") == user_id]

    if not my_apps:
        st.markdown('<div class="info-box">You haven\'t applied to any jobs yet.</div>', unsafe_allow_html=True)
        return

    st.markdown(f"**{len(my_apps)} application(s)**")
    for app in reversed(my_apps):
        ev  = app.get("evaluation", {})
        rec = ev.get("recommendation", "PENDING")
        score = ev.get("match_score", 0)
        color = "#4ade80" if rec == "SHORTLISTED" else "#f87171" if rec == "REJECTED" else "#fbbf24"
        with st.expander(f"Job: {app.get('job_id','')} — Score: {score}%"):
            st.markdown(f"**Result:** <span style='color:{color};font-weight:700'>{rec}</span>", unsafe_allow_html=True)
            st.markdown(f"**Applied:** {app.get('applied_at','')[:10]}")
            st.markdown(f"**App ID:** `{app.get('id')}`")


# ── Agent Status ───────────────────────────────────────────────────────────────
def page_agent_status():
    st.markdown('<div class="section-title">⚙️ Agent Status</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">A2A Agent health checks · Live via agent card discovery</div>', unsafe_allow_html=True)

    if st.button("🔄 Check All Agents", type="primary"):
        with st.spinner("Pinging all agents..."):
            data = api_get("/agents/status")

        if "error" in data:
            st.error(data["error"]); return

        agent_meta = {
            "job_posting":  ("Job Posting Agent",         "LangChain",  8001),
            "filtration":   ("Filtration Agent",           "CrewAI",     8002),
            "scheduling":   ("Interview Scheduling Agent", "LangGraph",  8003),
            "interview":    ("Real-Time Interview Agent",  "AutoGen",    8004),
            "hr":           ("HR Decision Agent",          "LangChain",  8005),
        }

        for key, info in data.items():
            name, framework, port = agent_meta.get(key, (key, "", 0))
            online = info.get("status") == "online"
            pill   = '<span class="pill-online">ONLINE</span>' if online else '<span class="pill-offline">OFFLINE</span>'
            st.markdown(f"""
            <div class="glass-card" style="padding:16px 20px; margin-bottom:8px;">
                <div style="display:flex; justify-content:space-between; align-items:center;">
                    <div>
                        <div style="color:white;font-weight:600">{name}</div>
                        <div style="color:rgba(255,255,255,0.4);font-size:0.78rem">{framework} · Port {port}</div>
                    </div>
                    {pill}
                </div>
            </div>""", unsafe_allow_html=True)


# ─── Main Router ───────────────────────────────────────────────────────────────
def main():
    if not is_logged_in():
        page_login()
        return

    page = render_sidebar()

    # Admin pages
    if page == "📊 Dashboard":
        page_dashboard()
    elif page == "📋 Post a Job":
        if not is_admin():
            st.error("Admin access required.")
        else:
            page_post_job()
    elif page == "📁 View Jobs":
        page_view_jobs(admin_mode=True)
    elif page == "📂 All Applications":
        if not is_admin():
            st.error("Admin access required.")
        else:
            page_all_applications()
    elif page == "📅 Interview Scheduling":
        if not is_admin():
            st.error("Admin access required.")
        else:
            page_scheduling()
    elif page == "🧠 AI Interview":
        page_interview(admin_mode=is_admin())
    elif page == "✅ HR Decision":
        if not is_admin():
            st.error("Admin access required.")
        else:
            page_hr_decision()
    elif page == "👥 User Management":
        if not is_admin():
            st.error("Admin access required.")
        else:
            page_user_management()
    elif page == "⚙️ Agent Status":
        page_agent_status()

    # Applicant pages
    elif page == "📋 Browse Jobs":
        page_view_jobs(admin_mode=False)
    elif page == "📤 Apply for Job":
        page_apply()
    elif page == "📁 My Applications":
        page_my_applications()
    elif page == "🧠 My Interview":
        page_interview(admin_mode=False)


if __name__ == "__main__":
    main()
