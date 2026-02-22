# 🤖 AI Hire: Next-Gen Autonomous Recruitment Pipeline

[![A2A Protocol](https://img.shields.io/badge/Protocol-A2A-blueviolet)](https://github.com/google/a2a-protocol)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**AI Hire** is a production-grade, end-to-end recruitment ecosystem powered by Google's **A2A (Agent-to-Agent) Protocol**. It orchestrates five specialized AI agents, each leveraging a distinct agentic framework (LangChain, CrewAI, LangGraph, AutoGen), to automate the entire hiring lifecycle—from job creation to final HR decision.

---

## 🏛️ System Architecture

The system follows a modular, distributed architecture where each agent acts as a standalone microservice communicating via the A2A protocol.

### System Overview in Action
![AI Hiring System Demo](static_files/HR%20hiring%20system%20with%20AI.gif)

*The above demonstration showcases the full multi-agent orchestration: from autonomous job generation to stateful candidate screening and AI-led interviews.*

### Core Components:
1.  **Premium Streamlit Dashboard**: A high-end "Glassmorphism" interface for administrators and applicants.
2.  **Flask Orchestration Layer**: Central hub managing RAG (Retrieval-Augmented Generation) state and A2A service discovery.
3.  **Autonomous Agent Cluster**: Five specialized agents operating on independent ports.

---

## 🤖 Meet the AI Agents

| Agent | Framework | Role | Expertise |
| :--- | :--- | :--- | :--- |
| **Talent Architect** | **LangChain** | Job Posting | Transforms intent into high-impact job descriptions. |
| **Elite Screener** | **CrewAI** | Filtration | Multi-agent CV analysis & scoring with 80% threshold. |
| **Logistics Lead** | **LangGraph** | Scheduling | Stateful workflow for Gmail invites & slot management. |
| **Digital Interviewer** | **AutoGen** | Interview | Multi-persona interactive sessions with deep behavioral analysis. |
| **HR Partner** | **LangChain** | HR Decision | Final synthesized assessment & automatic offer/rejection delivery. |

---

## ✨ Key Features

-   **🎭 Role-Based Access Control (RBAC)**: Secure "Admin" and "Applicant" portals with distinct workflows.
-   **💎 Premium Aesthetics**: Modern dark-mode UI with smooth transitions and real-time agent status tracking.
-   **📧 Automated Communication**: Seamless integration with Gmail for candidate invitations and results.
-   **📊 Real-time Analytics**: Comprehensive dashboard tracking pipeline velocity and conversion metrics.
-   **🔌 A2A Protocol Compliance**: Fully discoverable agents via `/.well-known/agent.json`.

---

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.10+
- OpenAI API Key
- Gmail App Password (for mail automation)

### 2. Installation
```bash
git clone https://github.com/your-username/ai-hiring-system.git
cd ai-hiring-system
pip install -r requirements.txt
```

### 3. Configuration
Rename `.env.example` to `.env` and configure your keys:
```env
OPENAI_API_KEY=sk-proj-...
GMAIL_APP_EMAIL=your-hr-email@gmail.com
GMAIL_APP_PASSWORD=xxxx-xxxx-xxxx-xxxx
```

### 4. Launch the Ecosystem
Execute the one-click launcher (Windows):
```powershell
./start_all.bat
```
*Or run manually as detailed in the technical docs.*

---

## 📖 Pipeline Walkthrough

### Step 1: Intelligent Job Creation
Admins provide a simple prompt; the **Talent Architect** generates a market-ready job description including required skills, department details, and salary benchmarks.

### Step 2: Autonomous Candidate Screening
Applicants upload resumes. The **Elite Screener** (CrewAI) performs a two-stage analysis (Extraction -> Scoring) to determine job-fit.

### Step 3: Stateful Interview Scheduling
Shortlisted candidates trigger the **Logistics Lead**. It manages a stateful LangGraph flow: Sending invitations -> Awaiting response -> Confirming slots.

### Step 4: Multi-Agent AI Interview
The **Digital Interviewer** generates unique questions based on the resume. Candidates answer through the UI, and AutoGen agents deliberate to produce a final score.

### Step 5: Final HR Synthesis
The **HR Partner** reviews the entire journey (CV score + Interview performance) to make the final "Hire/Reject" call and notifies the candidate via professional email.

---

## 🛠️ Technical Details

### A2A Service Discovery
Each agent exposes its capabilities via:
- `GET /.well-known/agent.json`
- `POST /` (JSON-RPC 2.0 `message/send`)

### Security
- **Auth**: Token-based authentication with SHA-256 password hashing.
- **Middleware**: Admin-only privilege guards on critical pipeline endpoints.

---

## 🤝 Contributing
We welcome contributions! Please see our [Contributing Guide](CONTRIBUTING.md) for details.

## 📄 License
Distributed under the MIT License. See `LICENSE` for more information.

---
---
**Maintainer:** [Naveen Kumar Vajja](mailto:Naveenkumar.vajja@gmail.com)

*Developed with ❤️ by the AI Recruitment Team*
