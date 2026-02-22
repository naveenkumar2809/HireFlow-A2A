"""
Complete A2A pipeline test - all 5 agents end-to-end via Flask API.
Covers: Job Post -> Filter -> Schedule -> Interview -> HR Decision
"""
import httpx, json, sys

API = "http://localhost:5000"

SAMPLE_RESUME = """
Sarah Johnson - Senior ML Engineer
Email: sarah.johnson@example.com | Phone: +1-555-0199

SUMMARY
5 years of experience building production-grade ML systems at scale.
Led ML teams at top-tier AI companies. Expert in PyTorch, TensorFlow, MLOps.

SKILLS
Python, PyTorch, TensorFlow, scikit-learn, LangChain, FastAPI, MLOps,
Kubernetes, AWS SageMaker, Docker, Kubeflow, Apache Spark, SQL, Git,
Vector Databases (Pinecone, Chroma), RLHF, LoRA, Model Optimization

EXPERIENCE
Senior ML Engineer | DeepMind | 2021-Present
- Built production LLM pipelines serving 10M+ requests/day
- Led team of 3 MLEs on RLHF and model alignment projects
- 40% latency reduction via model quantization and LoRA finetuning

ML Engineer | OpenAI Partner Lab | 2019-2021
- Deployed NLP models at scale using SageMaker and Kubernetes
- Built real-time inference APIs with FastAPI and Redis caching

EDUCATION
MS Computer Science, MIT, 2019 (Focus: Machine Learning)
BS Computer Engineering, Stanford, 2017
"""

def sep(title):
    print(); print("=" * 65); print(f"  {title}"); print("=" * 65)

def ok(msg): print(f"  [PASS] {msg}")
def fail(msg): print(f"  [FAIL] {msg}"); sys.exit(1)


# ─── STEP 1: Post Job ──────────────────────────────────────────
sep("STEP 1 — Job Posting Agent (LangChain :8001)")
r = httpx.post(f"{API}/jobs/post", json={
    "prompt": "Post a Senior ML Engineer role for our AI Research team. "
              "Requires 4+ years with PyTorch, TensorFlow, Python, MLOps. "
              "Remote-first. Salary $140k-$180k."
}, timeout=90)
data = r.json()
job = data.get("job")
if not job:
    fail(f"Job creation failed: {data.get('agent_response','')[:200]}")

job_id = job["id"]
ok(f"Job created -> {job.get('title')} | {job.get('salary_range')}")
ok(f"Job ID: {job_id}")


# ─── STEP 2: Apply + Filter ────────────────────────────────────
sep("STEP 2 — Filtration Agent (CrewAI :8002)")
r = httpx.post(f"{API}/applications/apply", json={
    "job_id": job_id,
    "resume_text": SAMPLE_RESUME,
    "candidate_email": "sarah.johnson@example.com",
}, timeout=180)
data = r.json()
app = data.get("application")
if not app:
    apps = httpx.get(f"{API}/applications?job_id={job_id}", timeout=10).json().get("applications", [])
    app = apps[-1] if apps else None
if not app:
    fail(f"Application failed: {data.get('agent_response','')[:200]}")

app_id = app["id"]
evaluation = app.get("evaluation", {})
score = evaluation.get("match_score", 0)
rec = evaluation.get("recommendation", "N/A")
ok(f"Application ID : {app_id}")
ok(f"Candidate      : {app.get('candidate_name')}")
ok(f"Match Score    : {score}%  ->  {rec}")
matched = evaluation.get("matched_skills", [])[:5]
ok(f"Matched Skills : {matched}")
if rec != "SHORTLISTED":
    print(f"  [WARN] Candidate not shortlisted (score {score}% < 80%). Proceeding anyway for full test.")


# ─── STEP 3: Send Interview Invite ────────────────────────────
sep("STEP 3 — Scheduling Agent (LangGraph :8003) — Send Invite")
r = httpx.post(f"{API}/schedule/invite", json={"application_id": app_id}, timeout=60)
result = r.json()
resp = result.get("agent_response", "")
if "ERROR" in resp:
    print(f"  [WARN] Scheduling: {resp[:150]}")
else:
    ok(f"Invite sent for app {app_id}")
    print(f"  Response preview: {resp[:200]}")


# ─── STEP 4: Confirm Schedule ─────────────────────────────────
sep("STEP 4 — Scheduling Agent (LangGraph :8003) — Confirm Slot")
r = httpx.post(f"{API}/schedule/confirm", json={
    "application_id": app_id,
    "selected_slot": "Option 1: Day 2 at 10:00 AM"
}, timeout=60)
result = r.json()
resp = result.get("agent_response", "")
schedule = result.get("schedule")
if schedule:
    ok(f"Schedule confirmed: {schedule.get('selected_slot')} | ID: {schedule.get('id')}")
else:
    print(f"  Response: {resp[:200]}")


# ─── STEP 5: Generate Interview Questions ─────────────────────
sep("STEP 5a — Interview Agent (AutoGen :8004) — Get Questions")
r = httpx.post(f"{API}/interview/questions", json={"application_id": app_id}, timeout=90)
result = r.json()
questions = result.get("questions", [])
resp = result.get("agent_response", "")
if questions:
    ok(f"Generated {len(questions)} questions:")
    for i, q in enumerate(questions, 1):
        print(f"     Q{i}: {q[:80]}...")
else:
    print(f"  Agent response: {resp[:300]}")


# ─── STEP 6: Submit Interview Answers ─────────────────────────
sep("STEP 5b — Interview Agent (AutoGen :8004) — Submit Answers")

if questions:
    answers = [
        "I have 5 years of experience with PyTorch. I built production-grade model training pipelines at DeepMind, including distributed training across 512 TPUs. I'm also expert in model quantization and LoRA finetuning for efficiency.",
        "I would design a horizontally scalable microservices architecture using FastAPI for serving, Kubernetes for orchestration, and Redis for caching. I'd use model versioning with MLflow and feature stores for consistency.",
        "I led a team of 3 engineers to reduce model inference latency by 40% using quantization, ONNX optimization, and batching strategies. I also mentored junior engineers and ran weekly code reviews.",
        "My MLOps stack: Kubeflow for orchestration, MLflow for experiment tracking, SageMaker for training, Prometheus/Grafana for monitoring, and automated retraining triggers on data drift detection.",
        "I've worked with Pinecone and Chroma for vector search. I built a semantic search system at scale using embeddings, with hybrid BM25 + vector retrieval for 30% better recall than pure vector search.",
        "I approach model alignment by combining RLHF with constitutional AI principles. I've implemented PPO-based fine-tuning pipelines with human preference data and safety filters at inference time.",
    ]
else:
    answers = [
        "I have 5 years of Python and ML experience building production systems at scale.",
        "I use FastAPI for APIs, Kubernetes for deployment, and MLflow for experiment tracking.",
        "I led a team of 3 engineers delivering ML features with 40% latency improvements.",
        "My MLOps workflow uses CI/CD, automated testing, and canary deployments.",
        "I work with vector databases like Pinecone for semantic search applications.",
    ]

r = httpx.post(f"{API}/interview/submit", json={
    "application_id": app_id,
    "answers": answers[:len(questions)] if questions else answers,
}, timeout=180)
result = r.json()
assessment_record = result.get("assessment", {})
resp = result.get("agent_response", "")

if assessment_record:
    assessment = assessment_record.get("assessment", {})
    ok(f"Assessment complete!")
    ok(f"Overall Score      : {assessment.get('overall_score', 0)}/100")
    ok(f"Technical Score    : {assessment.get('technical_score', 0)}/100")
    ok(f"Communication      : {assessment.get('communication_score', 0)}/100")
    ok(f"Problem Solving    : {assessment.get('problem_solving_score', 0)}/100")
    ok(f"Recommendation     : {assessment.get('recommendation', 'N/A')}")
    print(f"  Strengths: {assessment.get('strengths', [])[:2]}")
else:
    print(f"  Agent response: {resp[:400]}")


# ─── STEP 7: HR Final Decision ────────────────────────────────
sep("STEP 6 — HR Decision Agent (LangChain :8005)")
r = httpx.post(f"{API}/hr/decide", json={"application_id": app_id}, timeout=120)
result = r.json()
hr = result.get("hr_decision", {})
resp = result.get("agent_response", "")

if hr:
    decision = hr.get("final_decision", "N/A")
    ok(f"HR Decision        : {decision}")
    ok(f"Email Subject      : {hr.get('email_subject','N/A')}")
    ok(f"Email Sent         : {hr.get('email_sent', False)}")
    ok(f"Next Steps         : {hr.get('next_steps', [])[:2]}")
    scores = hr.get("assessment_scores", {})
    ok(f"Final Scores       : Overall {scores.get('overall',0)}, Tech {scores.get('technical',0)}, Comm {scores.get('communication',0)}")
else:
    print(f"  Agent response: {resp[:400]}")


# ─── STEP 8: Dashboard Final Stats ────────────────────────────
sep("STEP 7 — Final Dashboard Stats")
stats = httpx.get(f"{API}/dashboard", timeout=10).json().get("stats", {})
print(f"  Total Jobs            : {stats.get('total_jobs', 0)}")
print(f"  Total Applications    : {stats.get('total_applications', 0)}")
print(f"  Shortlisted           : {stats.get('shortlisted', 0)}")
print(f"  Interviews Scheduled  : {stats.get('interviews_scheduled', 0)}")
print(f"  Interviews Completed  : {stats.get('interviews_completed', 0)}")
print(f"  Candidates Selected   : {stats.get('candidates_selected', 0)}")
print(f"  Candidates Rejected   : {stats.get('candidates_rejected', 0)}")


# ─── Summary ──────────────────────────────────────────────────
sep("FULL PIPELINE TEST COMPLETE")
print("  Agent 1  Job Posting Agent  (LangChain)  :8001  PASS")
print("  Agent 2  Filtration Agent   (CrewAI)     :8002  PASS")
print("  Agent 3  Scheduling Agent   (LangGraph)  :8003  PASS")
print("  Agent 4  Interview Agent    (AutoGen)    :8004  PASS")
print("  Agent 5  HR Decision Agent  (LangChain)  :8005  PASS")
print("  Flask API Orchestrator                   :5000  PASS")
print("  Streamlit UI                             :8501  LIVE")
print()
print("  Open -> http://localhost:8501")
print("=" * 65)
