"""
Agent 5: HR Decision Agent
Framework: LangChain (LCEL chains + structured output)
Port: 8005

Receives candidate assessment from the Interview Agent, makes a final
SELECTED / REJECTED decision, and sends a professional email to the candidate.
"""

import asyncio
import json
import os
import re
import smtplib
import sys
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import uvicorn
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser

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

GMAIL_EMAIL = os.getenv("GMAIL_APP_EMAIL", "")
GMAIL_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")


# ─── LangChain HR Decision Chain ──────────────────────────────────────────────

HR_DECISION_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are a senior HR manager making final hiring decisions based on interview assessments.
        
        Review the candidate assessment objectively and:
        1. Validate the interview agent's recommendation
        2. Craft a professional, empathetic email response
        3. For SELECTED candidates: include congratulations, next steps, and offer details
        4. For REJECTED candidates: be respectful, encouraging, and provide constructive feedback
        
        Return a JSON object with:
        - final_decision: "SELECTED" or "REJECTED"
        - email_subject: string
        - email_body_html: complete HTML email body (professional, styled)
        - internal_notes: string (HR internal notes, not sent to candidate)
        - next_steps: list of strings (for selected candidates) or empty list
        
        Return ONLY valid JSON."""
    ),
    (
        "human",
        """Make a final hiring decision for this candidate:

CANDIDATE: {candidate_name}
POSITION: {job_title}
COMPANY EMAIL FROM: {sender_email}

INTERVIEW ASSESSMENT:
{assessment_json}

JOB DESCRIPTION SUMMARY:
{job_summary}

Draft the appropriate email and make the final decision."""
    ),
])


def create_hr_chain():
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.4,
        api_key=OPENAI_API_KEY,
    )
    return HR_DECISION_PROMPT | llm | StrOutputParser()


HR_CHAIN = create_hr_chain()


def send_hr_email(to_email: str, subject: str, html_body: str) -> bool:
    """Send HR decision email via Gmail SMTP."""
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = GMAIL_EMAIL
        msg["To"] = to_email
        msg.attach(MIMEText(html_body, "html"))

        if GMAIL_EMAIL and GMAIL_PASSWORD and "@" in to_email:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(GMAIL_EMAIL, GMAIL_PASSWORD)
                server.sendmail(GMAIL_EMAIL, to_email, msg.as_string())
            return True
        else:
            print(f"[DEMO] Would send email to {to_email}: {subject}")
            return True  # Simulate success
    except Exception as e:
        print(f"Email send error: {e}")
        return False


class HRAgent:
    """LangChain-powered HR Decision Agent."""

    async def process_assessment(self, application_id: str) -> dict:
        """Process candidate assessment and send decision email."""
        # Fetch assessment
        assessment_record = data_store.get_assessment(application_id)
        if not assessment_record:
            raise ValueError(f"No assessment found for application {application_id}")

        # Fetch application
        apps = data_store.get_applications()
        app = next((a for a in apps if a["id"] == application_id), None)
        if not app:
            raise ValueError(f"Application {application_id} not found")

        # Fetch job
        job = data_store.get_job(app["job_id"]) or {}

        assessment = assessment_record.get("assessment", {})
        candidate_name = app.get("candidate_name", "Candidate")
        candidate_email = app.get("candidate_email", "")
        job_title = job.get("title", "the position")

        job_summary = (
            f"Title: {job.get('title', 'N/A')}\n"
            f"Department: {job.get('department', 'N/A')}\n"
            f"Required Skills: {', '.join(job.get('required_skills', []))}\n"
            f"Salary: {job.get('salary_range', 'N/A')}"
        )

        # Use LangChain LCEL chain to make HR decision
        raw_output = await HR_CHAIN.ainvoke({
            "candidate_name": candidate_name,
            "job_title": job_title,
            "sender_email": GMAIL_EMAIL or "hr@company.com",
            "assessment_json": json.dumps(assessment, indent=2),
            "job_summary": job_summary,
        })

        raw_output = raw_output.strip().strip("```json").strip("```").strip()

        try:
            match = re.search(r'\{.*\}', raw_output, re.DOTALL)
            if match:
                hr_decision = json.loads(match.group())
            else:
                hr_decision = json.loads(raw_output)
        except json.JSONDecodeError:
            # Fallback decision based on interview recommendation
            interview_rec = assessment.get("recommendation", "NOT_SELECTED")
            final = "SELECTED" if interview_rec == "SELECTED" else "REJECTED"
            hr_decision = {
                "final_decision": final,
                "email_subject": f"Interview Result - {job_title}",
                "email_body_html": f"<p>Dear {candidate_name}, your interview result is: {final}</p>",
                "internal_notes": "HR decision generated via fallback",
                "next_steps": [],
            }

        # Send email to candidate
        email_sent = send_hr_email(
            to_email=candidate_email,
            subject=hr_decision.get("email_subject", f"Interview Result - {job_title}"),
            html_body=hr_decision.get("email_body_html", ""),
        )

        # Save HR decision to store
        saved_decision = data_store.add_hr_decision({
            "application_id": application_id,
            "candidate_name": candidate_name,
            "candidate_email": candidate_email,
            "job_title": job_title,
            "final_decision": hr_decision.get("final_decision", "REJECTED"),
            "email_subject": hr_decision.get("email_subject", ""),
            "internal_notes": hr_decision.get("internal_notes", ""),
            "next_steps": hr_decision.get("next_steps", []),
            "email_sent": email_sent,
            "assessment_scores": {
                "overall": assessment.get("overall_score", 0),
                "technical": assessment.get("technical_score", 0),
                "communication": assessment.get("communication_score", 0),
            },
        })

        # Update application status
        final_status = (
            "selected" if hr_decision.get("final_decision") == "SELECTED" else "rejected"
        )
        data_store.update_application(application_id, {"status": final_status})

        return {**saved_decision, "hr_decision": hr_decision}


class HRAgentExecutor(AgentExecutor):
    """A2A Agent Executor for the HR Decision Agent using LangChain."""

    def __init__(self):
        self.agent = HRAgent()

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
            application_id = payload.get("application_id", "")
        except (json.JSONDecodeError, AttributeError):
            await event_queue.enqueue_event(
                new_agent_text_message(
                    "Invalid input. Expected JSON with 'application_id'."
                )
            )
            return

        if not application_id:
            await event_queue.enqueue_event(
                new_agent_text_message("'application_id' is required.")
            )
            return

        try:
            result = await self.agent.process_assessment(application_id)
            hr_decision = result.get("hr_decision", {})
            final_decision = hr_decision.get("final_decision", "REJECTED")
            next_steps = hr_decision.get("next_steps", [])

            icon = "SELECTED" if final_decision == "SELECTED" else "REJECTED"

            response = (
                f"HR Decision Complete!\n\n"
                f"**Decision ID:** {result['id']}\n"
                f"**Candidate:** {result['candidate_name']}\n"
                f"**Position:** {result['job_title']}\n"
                f"**Final Decision:** {icon}\n\n"
                f"**Assessment Scores:**\n"
                f"  Overall: {result['assessment_scores'].get('overall', 0)}/100\n"
                f"  Technical: {result['assessment_scores'].get('technical', 0)}/100\n"
                f"  Communication: {result['assessment_scores'].get('communication', 0)}/100\n\n"
                f"**Email Sent:** {'Yes' if result['email_sent'] else 'No (Demo Mode)'}\n"
                f"**Email Subject:** {result['email_subject']}\n\n"
                + (
                    f"**Next Steps for Candidate:**\n" + "\n".join([f"- {s}" for s in next_steps])
                    if next_steps else ""
                ) +
                f"\n\n**Internal Notes:** {result['internal_notes']}"
            )

            await event_queue.enqueue_event(new_agent_text_message(response))

        except Exception as e:
            await event_queue.enqueue_event(
                new_agent_text_message(f"HR Agent error: {str(e)}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


if __name__ == "__main__":
    skill = AgentSkill(
        id="hr_decision",
        name="HR Final Decision & Email",
        description=(
            "Reviews interview assessments, makes final SELECTED/REJECTED decisions using LangChain, "
            "and sends professional decision emails to candidates via Gmail."
        ),
        tags=["hr", "decision", "email", "langchain"],
        examples=[
            '{"application_id": "app_1"}',
        ],
    )

    agent_card = AgentCard(
        name="HR Decision Agent",
        description=(
            "A LangChain-powered HR agent that reviews interview assessments, makes final hiring decisions, "
            "and sends personalized selection or rejection emails to candidates."
        ),
        url="http://localhost:8005/",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_executor=HRAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    print("HR Decision Agent (LangChain) starting on port 8005...")
    uvicorn.run(server.build(), host="0.0.0.0", port=8005)
