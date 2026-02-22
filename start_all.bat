@echo off
echo ========================================
echo    Next-Gen AI Hiring System Launcher
echo ========================================
echo.
echo Installing dependencies...
pip install -r requirements.txt
echo.
echo ========================================
echo Starting all 5 agents + Flask API...
echo ========================================
echo.

cd /d "%~dp0"

echo [1/6] Starting Job Posting Agent (LangChain) on port 8001...
start "Job Posting Agent - LangChain" cmd /k "python agents/job_posting_agent/agent.py"
timeout /t 2 /nobreak >nul

echo [2/6] Starting Filtration Agent (CrewAI) on port 8002...
start "Filtration Agent - CrewAI" cmd /k "python agents/filtration_agent/agent.py"
timeout /t 2 /nobreak >nul

echo [3/6] Starting Scheduling Agent (LangGraph) on port 8003...
start "Scheduling Agent - LangGraph" cmd /k "python agents/scheduling_agent/agent.py"
timeout /t 2 /nobreak >nul

echo [4/6] Starting Interview Agent (AutoGen) on port 8004...
start "Interview Agent - AutoGen" cmd /k "python agents/interview_agent/agent.py"
timeout /t 2 /nobreak >nul

echo [5/6] Starting HR Decision Agent (LangChain) on port 8005...
start "HR Decision Agent - LangChain" cmd /k "python agents/hr_agent/agent.py"
timeout /t 3 /nobreak >nul

echo [6/6] Starting Flask Orchestration API on port 5000...
start "Flask API - Orchestrator" cmd /k "python flask_api/app.py"
timeout /t 3 /nobreak >nul

echo.
echo ========================================
echo Starting Streamlit UI on port 8501...
echo ========================================
start "Streamlit UI" cmd /k "streamlit run streamlit_ui/app.py --server.port 8501"

echo.
echo ========================================
echo All services started!
echo.
echo  UI:         http://localhost:8501
echo  Flask API:  http://localhost:5000
echo  Agent 1:    http://localhost:8001
echo  Agent 2:    http://localhost:8002
echo  Agent 3:    http://localhost:8003
echo  Agent 4:    http://localhost:8004
echo  Agent 5:    http://localhost:8005
echo ========================================
echo.
pause
