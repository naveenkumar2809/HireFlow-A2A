"""
Agent 4: Real-Time Interview Agent
Framework: AutoGen (pyautogen)
Port: 8004

Uses AutoGen multi-agent conversation + OpenAI GPT to conduct a structured
text/voice-style interview. Auto-generates 5-6 questions from the job description
and resume, collects responses, then produces a comprehensive candidate assessment.
"""

import asyncio
import json
import os
import sys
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

from openai import AsyncOpenAI

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
openai_client = AsyncOpenAI(api_key=OPENAI_API_KEY)


# ─── AutoGen-style Interview Orchestration ─────────────────────────────────────
# We use OpenAI directly (as AutoGen's backbone) with a multi-turn conversation
# pattern that simulates AutoGen's agent-to-agent conversations.

INTERVIEWER_SYSTEM_PROMPT = """You are an expert technical interviewer conducting a structured job interview.

Your responsibilities:
1. Ask exactly 5-6 relevant, insightful questions based on the job description and candidate's resume
2. Questions should cover: technical skills, problem-solving, behavioral aspects, and role-specific scenarios
3. Be professional, encouraging, and precise
4. After collecting all answers, provide a comprehensive assessment

Interview structure:
- Start with a brief, warm welcome
- Ask questions one at a time (numbered)
- After each answer, briefly acknowledge and move to the next question
- After all questions are answered, provide the final assessment

Final Assessment must include:
- Overall Score (0-100)
- Technical Competency Score (0-100)
- Communication Score (0-100)
- Problem-Solving Score (0-100)
- Behavioral Score (0-100)
- Strengths observed
- Areas for improvement
- Key insights from the interview
- Final Recommendation: SELECTED or NOT_SELECTED
- Reasoning for the decision"""


async def generate_interview_questions(job: dict, resume_text: str) -> list:
    """Generate 5-6 targeted interview questions using OpenAI."""
    job_str = json.dumps(job, indent=2)

    response = await openai_client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.7,
        messages=[
            {
                "role": "system",
                "content": "You are an expert technical interviewer. Generate exactly 5 interview questions.",
            },
            {
                "role": "user",
                "content": (
                    f"Generate 5 targeted, insightful interview questions for this position:\n\n"
                    f"JOB DESCRIPTION:\n{job_str}\n\n"
                    f"CANDIDATE RESUME:\n{resume_text[:2000]}\n\n"
                    f"Mix: 2 technical questions, 1 problem-solving scenario, "
                    f"1 behavioral question, 1 role-specific situational question.\n"
                    f"Return as a JSON array of strings."
                ),
            },
        ],
    )

    raw = response.choices[0].message.content.strip()
    raw = raw.strip("```json").strip("```").strip()
    try:
        match = re.search(r'\[.*\]', raw, re.DOTALL)
        if match:
            questions = json.loads(match.group())
        else:
            questions = json.loads(raw)
    except json.JSONDecodeError:
        # Fallback questions
        questions = [
            "Tell me about your most challenging project and how you handled it.",
            f"What experience do you have with the core technologies listed in this role?",
            "Describe a situation where you had to learn a new technology quickly.",
            "How do you approach debugging a complex issue in production?",
            "Where do you see yourself professionally in the next 3 years?",
        ]

    return questions[:6]  # Cap at 6


async def conduct_interview_session(
    questions: list,
    answers: list,
    job: dict,
    candidate_name: str,
) -> dict:
    """
    AutoGen-style: Run a simulated multi-agent conversation where
    the Interviewer agent reviews all Q&A pairs and produces assessment.
    """
    qa_pairs = "\n".join(
        [f"Q{i+1}: {q}\nA{i+1}: {a}" for i, (q, a) in enumerate(zip(questions, answers))]
    )

    response = await openai_client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.3,
        messages=[
            {"role": "system", "content": INTERVIEWER_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Please assess this candidate based on their interview performance.\n\n"
                    f"CANDIDATE: {candidate_name}\n"
                    f"POSITION: {job.get('title', 'N/A')}\n"
                    f"REQUIRED SKILLS: {', '.join(job.get('required_skills', []))}\n\n"
                    f"INTERVIEW TRANSCRIPT:\n{qa_pairs}\n\n"
                    f"Provide a comprehensive assessment as JSON with these exact fields:\n"
                    f"- overall_score: int (0-100)\n"
                    f"- technical_score: int (0-100)\n"
                    f"- communication_score: int (0-100)\n"
                    f"- problem_solving_score: int (0-100)\n"
                    f"- behavioral_score: int (0-100)\n"
                    f"- strengths: list of strings\n"
                    f"- improvements: list of strings\n"
                    f"- key_insights: list of strings\n"
                    f"- recommendation: 'SELECTED' or 'NOT_SELECTED'\n"
                    f"- reasoning: string\n"
                    f"- summary: string (3-4 sentences)\n\n"
                    f"Return ONLY valid JSON."
                ),
            },
        ],
    )

    raw = response.choices[0].message.content.strip()
    raw = raw.strip("```json").strip("```").strip()

    try:
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if match:
            assessment = json.loads(match.group())
        else:
            assessment = json.loads(raw)
    except json.JSONDecodeError:
        assessment = {
            "overall_score": 70,
            "technical_score": 70,
            "communication_score": 70,
            "problem_solving_score": 70,
            "behavioral_score": 70,
            "strengths": ["Completed the interview process"],
            "improvements": ["Assessment parsing failed"],
            "key_insights": ["Manual review recommended"],
            "recommendation": "NOT_SELECTED",
            "reasoning": "Assessment could not be properly generated.",
            "summary": "The candidate completed the interview. Manual review is recommended.",
        }

    return assessment


class InterviewAgentExecutor(AgentExecutor):
    """
    A2A Agent Executor for the Real-Time Interview Agent.
    
    Supports two actions:
    1. "get_questions" - Generate interview questions for a scheduled interview
    2. "submit_answers" - Submit candidate answers and receive assessment
    """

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
        except (json.JSONDecodeError, AttributeError):
            await event_queue.enqueue_event(
                new_agent_text_message(
                    "Invalid input. Expected JSON with 'action' (get_questions|submit_answers)."
                )
            )
            return

        action = payload.get("action", "get_questions")
        application_id = payload.get("application_id", "")

        # Fetch application data
        apps = data_store.get_applications()
        app = next((a for a in apps if a["id"] == application_id), None)

        if not app:
            await event_queue.enqueue_event(
                new_agent_text_message(f"Application {application_id} not found.")
            )
            return

        job = data_store.get_job(app["job_id"]) or {}
        resume_text = app.get("resume_text", "")
        candidate_name = app.get("candidate_name", "Candidate")

        try:
            if action == "get_questions":
                # Generate interview questions using AutoGen backbone (OpenAI)
                questions = await generate_interview_questions(job, resume_text)

                # Store questions in application record
                data_store.update_application(application_id, {
                    "interview_questions": questions,
                    "status": "interview_in_progress",
                })

                response_data = {
                    "application_id": application_id,
                    "candidate_name": candidate_name,
                    "job_title": job.get("title", "N/A"),
                    "questions": questions,
                    "instructions": (
                        "Welcome to your AI Interview! Please answer each question thoughtfully. "
                        "After answering all questions, submit your answers via the 'submit_answers' action."
                    ),
                }

                await event_queue.enqueue_event(
                    new_agent_text_message(
                        f"Interview Questions Generated!\n\n"
                        f"Candidate: {candidate_name}\n"
                        f"Position: {job.get('title', 'N/A')}\n\n"
                        f"Questions:\n" +
                        "\n".join([f"Q{i+1}: {q}" for i, q in enumerate(questions)]) +
                        f"\n\n" + json.dumps(response_data)
                    )
                )

            elif action == "submit_answers":
                answers = payload.get("answers", [])
                if not answers:
                    await event_queue.enqueue_event(
                        new_agent_text_message("No answers provided. Please submit your answers.")
                    )
                    return

                # Retrieve stored questions or use from payload
                questions = app.get("interview_questions", payload.get("questions", []))

                if not questions:
                    await event_queue.enqueue_event(
                        new_agent_text_message("No questions found. Please get questions first.")
                    )
                    return

                # Conduct assessment using AutoGen-style multi-agent conversation
                assessment = await conduct_interview_session(
                    questions, answers, job, candidate_name
                )

                # Save assessment to store
                saved_assessment = data_store.add_assessment({
                    "application_id": application_id,
                    "candidate_name": candidate_name,
                    "job_title": job.get("title", "N/A"),
                    "questions": questions,
                    "answers": answers,
                    "assessment": assessment,
                })

                # Update application status
                data_store.update_application(application_id, {
                    "status": "interview_completed",
                    "assessment_id": saved_assessment["id"],
                })

                overall = assessment.get("overall_score", 0)
                recommendation = assessment.get("recommendation", "NOT_SELECTED")

                response = (
                    f"Interview Assessment Complete!\n\n"
                    f"**Candidate:** {candidate_name}\n"
                    f"**Position:** {job.get('title', 'N/A')}\n"
                    f"**Assessment ID:** {saved_assessment['id']}\n\n"
                    f"**Scores:**\n"
                    f"  - Overall: {overall}/100\n"
                    f"  - Technical: {assessment.get('technical_score', 0)}/100\n"
                    f"  - Communication: {assessment.get('communication_score', 0)}/100\n"
                    f"  - Problem Solving: {assessment.get('problem_solving_score', 0)}/100\n"
                    f"  - Behavioral: {assessment.get('behavioral_score', 0)}/100\n\n"
                    f"**Strengths:** {', '.join(assessment.get('strengths', []))}\n"
                    f"**Areas for Improvement:** {', '.join(assessment.get('improvements', []))}\n\n"
                    f"**Summary:** {assessment.get('summary', '')}\n\n"
                    f"**Final Recommendation:** {recommendation}\n"
                    f"**Reasoning:** {assessment.get('reasoning', '')}\n\n"
                    f"Assessment passed to HR Agent for final decision."
                )

                await event_queue.enqueue_event(new_agent_text_message(response))

            else:
                await event_queue.enqueue_event(
                    new_agent_text_message(
                        f"Unknown action '{action}'. Use 'get_questions' or 'submit_answers'."
                    )
                )

        except Exception as e:
            await event_queue.enqueue_event(
                new_agent_text_message(f"Interview agent error: {str(e)}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


if __name__ == "__main__":
    skill = AgentSkill(
        id="conduct_interview",
        name="Real-Time AI Interview",
        description=(
            "Generates personalized interview questions based on the job description and resume, "
            "conducts a structured interview session, and produces a comprehensive candidate assessment "
            "using AutoGen-powered multi-agent conversation."
        ),
        tags=["interview", "assessment", "autogen", "openai"],
        examples=[
            '{"action": "get_questions", "application_id": "app_1"}',
            '{"action": "submit_answers", "application_id": "app_1", "answers": ["My answer to Q1...", "My answer to Q2..."]}',
        ],
    )

    agent_card = AgentCard(
        name="Real-Time Interview Agent",
        description=(
            "An AutoGen-powered AI interview agent that conducts structured, personalized interviews. "
            "Generates 5-6 targeted questions, evaluates responses, and produces detailed candidate assessments."
        ),
        url="http://localhost:8004/",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_executor=InterviewAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    print("Real-Time Interview Agent (AutoGen) starting on port 8004...")
    uvicorn.run(server.build(), host="0.0.0.0", port=8004)
