import httpx
import json
import sys

print("=" * 60)
print("STEP 1: Checking all 5 A2A Agent Cards (Discovery)")
print("=" * 60)

agents = [
    ("Job Posting Agent (LangChain)", "http://localhost:8001"),
    ("Filtration Agent (CrewAI)",     "http://localhost:8002"),
    ("Scheduling Agent (LangGraph)",  "http://localhost:8003"),
    ("Interview Agent (AutoGen)",     "http://localhost:8004"),
    ("HR Decision Agent (LangChain)","http://localhost:8005"),
]

all_ok = True
for name, url in agents:
    try:
        r = httpx.get(f"{url}/.well-known/agent.json", timeout=5)
        card = r.json()
        port = url.split(":")[-1]
        print(f"  [OK] {name}")
        print(f"       A2A Card Name : {card.get('name')}")
        print(f"       Port          : {port}")
        print(f"       Skills        : {[s['id'] for s in card.get('skills', [])]}")
    except Exception as e:
        print(f"  [FAIL] {name}: {e}")
        all_ok = False

print()
print("=" * 60)
print("STEP 2: Flask API Health Check")
print("=" * 60)
try:
    r = httpx.get("http://localhost:5000/health", timeout=5)
    print(f"  Status: {r.status_code}")
    print(f"  Response: {r.json()}")
except Exception as e:
    print(f"  [FAIL] Flask API: {e}")
    all_ok = False

print()
print("=" * 60)
print("STEP 3: Flask /agents/status endpoint")
print("=" * 60)
try:
    r = httpx.get("http://localhost:5000/agents/status", timeout=10)
    statuses = r.json()
    for agent_key, info in statuses.items():
        status = info.get("status", "unknown")
        icon = "ONLINE" if status == "online" else "OFFLINE"
        print(f"  [{icon}] {agent_key:20s} -> {info.get('url')}")
except Exception as e:
    print(f"  [FAIL] agents/status: {e}")

print()
print("=" * 60)
result = "ALL AGENTS RUNNING" if all_ok else "SOME AGENTS FAILED"
print(f"  Result: {result}")
print("=" * 60)
