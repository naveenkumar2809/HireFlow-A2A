"""
Agent 2: Filtration Agent
Framework: CrewAI
Port: 8002

Uses CrewAI with an OpenAI LLM to parse candidate resumes (PDF/text),
compare them against job descriptions, compute a match score, and filter
candidates who score >= 80%.
"""

import asyncio
import base64
import io
import os
import sys
import json
import re

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import uvicorn
from dotenv import load_dotenv

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
)
from a2a.utils import new_agent_text_message

from shared import data_store

load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

from crewai import Agent, Task, Crew, LLM
from openai import OpenAI

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# CrewAI LLM configuration using OpenAI
crewai_llm = LLM(
    model="gpt-4o-mini",
    api_key=OPENAI_API_KEY,
)


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes using pdfplumber."""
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
        return f"Could not extract PDF text: {str(e)}"


def extract_email_from_text(text: str) -> str:
    """Extract email address from resume text."""
    match = re.search(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text)
    return match.group() if match else "no-email-found@example.com"


def extract_name_from_text(text: str) -> str:
    """Extract candidate name (first non-empty line as heuristic)."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[0] if lines else "Unknown Candidate"


def create_filtration_crew(resume_text: str, job_description: dict) -> tuple[Crew, Task]:
    """Create a CrewAI crew for resume filtration."""

    job_str = json.dumps(job_description, indent=2)

    # Resume Parser Agent
    resume_parser = Agent(
        role="Resume Parser and Analyst",
        goal="Parse the candidate's resume and extract all relevant information including skills, experience, education, and contact details",
        backstory=(
            "You are an expert HR analyst with 15 years of experience parsing resumes. "
            "You have an eye for detail and can quickly identify key qualifications. "
            "You extract structured information from unstructured resume text."
        ),
        llm=crewai_llm,
        verbose=False,
        allow_delegation=False,
    )

    # Job Match Evaluator Agent
    job_matcher = Agent(
        role="Job Match Evaluator",
        goal="Compare the parsed resume information with the job requirements and compute an accurate match score",
        backstory=(
            "You are a senior technical recruiter who specializes in matching candidates to job requirements. "
            "You evaluate candidates objectively based on skills match, experience level, and overall fit. "
            "You always provide a numerical match score from 0-100 with detailed reasoning."
        ),
        llm=crewai_llm,
        verbose=False,
        allow_delegation=False,
    )

    # Parse Resume Task
    parse_task = Task(
        description=(
            f"Parse this resume thoroughly and extract all information:\n\n"
            f"RESUME TEXT:\n{resume_text}\n\n"
            f"Extract: name, email, phone, years of experience, all technical skills, "
            f"education, previous roles, and any certifications."
        ),
        expected_output=(
            "A structured summary of the candidate including: name, email, total years of experience, "
            "list of technical skills, education background, and work history summary."
        ),
        agent=resume_parser,
    )

    # Match Evaluation Task
    match_task = Task(
        description=(
            f"Based on the parsed resume, evaluate the match against this job description:\n\n"
            f"JOB DESCRIPTION:\n{job_str}\n\n"
            f"Provide a JSON output with these exact fields:\n"
            f"- match_score: integer from 0-100\n"
            f"- candidate_name: string\n"
            f"- candidate_email: string\n"
            f"- years_of_experience: number\n"
            f"- matched_skills: list of skills that match job requirements\n"
            f"- missing_skills: list of required skills the candidate lacks\n"
            f"- strengths: list of 3 candidate strengths\n"
            f"- concerns: list of concerns or gaps\n"
            f"- recommendation: 'SHORTLISTED' if score >= 80, else 'REJECTED'\n"
            f"- summary: 2-3 sentence evaluation summary\n\n"
            f"Return ONLY valid JSON."
        ),
        expected_output="A JSON object with match_score, candidate_name, candidate_email, matched_skills, missing_skills, strengths, concerns, recommendation, and summary.",
        agent=job_matcher,
        context=[parse_task],
    )

    crew = Crew(
        agents=[resume_parser, job_matcher],
        tasks=[parse_task, match_task],
        verbose=False,
    )

    return crew, match_task


class FiltrationAgent:
    """CrewAI-powered Resume Filtration Agent."""

    async def filter_resume(self, resume_text: str, job_id: str) -> dict:
        """Filter a resume against a job description using CrewAI."""
        job = data_store.get_job(job_id)
        if not job:
            raise ValueError(f"Job with ID {job_id} not found.")

        crew, match_task = create_filtration_crew(resume_text, job)

        # Run CrewAI in a thread to avoid blocking the event loop
        loop = asyncio.get_event_loop()
        result = await loop.run_in_executor(None, crew.kickoff)

        # Parse the JSON result from CrewAI's output
        raw_output = str(result)
        raw_output = raw_output.strip().strip("```json").strip("```").strip()

        try:
            # Try to find JSON in the output
            match = re.search(r'\{.*\}', raw_output, re.DOTALL)
            if match:
                evaluation = json.loads(match.group())
            else:
                evaluation = json.loads(raw_output)
        except json.JSONDecodeError:
            # Fallback evaluation
            evaluation = {
                "match_score": 50,
                "candidate_name": extract_name_from_text(resume_text),
                "candidate_email": extract_email_from_text(resume_text),
                "years_of_experience": 0,
                "matched_skills": [],
                "missing_skills": [],
                "strengths": [],
                "concerns": ["Could not parse resume evaluation"],
                "recommendation": "REJECTED",
                "summary": "Resume evaluation failed. Manual review required.",
            }

        # Ensure recommendation is based on score
        score = evaluation.get("match_score", 0)
        evaluation["recommendation"] = "SHORTLISTED" if score >= 80 else "REJECTED"

        # Extract email from resume if not found by LLM
        if not evaluation.get("candidate_email") or "no-email" in evaluation.get("candidate_email", ""):
            evaluation["candidate_email"] = extract_email_from_text(resume_text)

        return evaluation


class FiltrationAgentExecutor(AgentExecutor):
    """A2A Agent Executor for the Filtration Agent using CrewAI."""

    def __init__(self):
        self.agent = FiltrationAgent()

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        user_message = ""
        if context.message and context.message.parts:
            for part in context.message.parts:
                if hasattr(part, 'root') and hasattr(part.root, 'text'):
                    user_message += part.root.text
                elif hasattr(part, 'text'):
                    user_message += part.text

        try:
            payload = json.loads(user_message)
            job_id = payload.get("job_id", "")
            resume_text = payload.get("resume_text", "")
            candidate_email = payload.get("candidate_email", "")
        except (json.JSONDecodeError, AttributeError):
            await event_queue.enqueue_event(
                new_agent_text_message(
                    "Invalid input. Send JSON with 'job_id', 'resume_text', and optionally 'candidate_email'."
                )
            )
            return

        if not job_id or not resume_text:
            await event_queue.enqueue_event(
                new_agent_text_message("Both 'job_id' and 'resume_text' are required.")
            )
            return

        try:
            evaluation = await self.agent.filter_resume(resume_text, job_id)

            # Override email from payload if provided
            if candidate_email:
                evaluation["candidate_email"] = candidate_email

            # Save application to store
            application = data_store.add_application({
                "job_id": job_id,
                "candidate_name": evaluation.get("candidate_name", "Unknown"),
                "candidate_email": evaluation.get("candidate_email", ""),
                "resume_text": resume_text,
                "evaluation": evaluation,
                "match_score": evaluation.get("match_score", 0),
                "status": "shortlisted" if evaluation["recommendation"] == "SHORTLISTED" else "rejected",
            })

            score = evaluation.get("match_score", 0)
            recommendation = evaluation["recommendation"]

            response = (
                f"Resume Evaluation Complete!\n\n"
                f"**Application ID:** {application['id']}\n"
                f"**Candidate:** {evaluation.get('candidate_name', 'N/A')}\n"
                f"**Email:** {evaluation.get('candidate_email', 'N/A')}\n"
                f"**Match Score:** {score}%\n"
                f"**Recommendation:** {recommendation}\n\n"
                f"**Matched Skills:** {', '.join(evaluation.get('matched_skills', []))}\n"
                f"**Missing Skills:** {', '.join(evaluation.get('missing_skills', []))}\n\n"
                f"**Summary:** {evaluation.get('summary', '')}\n\n"
                + (
                    f"The candidate has been shortlisted! Scheduling agent will send an interview invite."
                    if recommendation == "SHORTLISTED"
                    else f"The candidate did not meet the 80% threshold. HR will send a rejection notice."
                )
            )

            result_data = json.dumps({
                "application_id": application["id"],
                "evaluation": evaluation,
                "status": application["status"],
            })

            await event_queue.enqueue_event(new_agent_text_message(response))

        except Exception as e:
            await event_queue.enqueue_event(
                new_agent_text_message(f"Error filtering resume: {str(e)}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


if __name__ == "__main__":
    skill = AgentSkill(
        id="filter_resume",
        name="Filter Resume Against Job Description",
        description=(
            "Parses a candidate's resume using CrewAI agents, computes a match score against "
            "the job requirements, and recommends SHORTLISTED (>=80%) or REJECTED."
        ),
        tags=["hr", "recruitment", "resume-screening", "crewai"],
        examples=[
            '{"job_id": "job_1", "resume_text": "John Doe, Python developer with 5 years..."}',
        ],
    )

    agent_card = AgentCard(
        name="Filtration Agent",
        description=(
            "A CrewAI-powered agent that uses multiple AI sub-agents to parse resumes "
            "and evaluate candidate-to-job fit, filtering out candidates below 80% match."
        ),
        url="http://localhost:8002/",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_executor=FiltrationAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    print("Filtration Agent (CrewAI) starting on port 8002...")
    uvicorn.run(server.build(), host="0.0.0.0", port=8002)
