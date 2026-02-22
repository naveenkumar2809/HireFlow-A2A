"""
Agent 3: Interview Scheduling Agent
Framework: LangGraph
Port: 8003

Uses LangGraph to orchestrate a stateful interview scheduling workflow:
1. Sends interview invitation email to shortlisted candidates via Gmail
2. Allows candidates to confirm/schedule their interview slot
3. Records the confirmed schedule in the data store
"""

import asyncio
import json
import os
import re
import smtplib
import sys
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Annotated, TypedDict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

import uvicorn
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain.schema import HumanMessage, SystemMessage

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


# ─── LangGraph State Definition ──────────────────────────────────────────────

class SchedulingState(TypedDict):
    application_id: str
    candidate_name: str
    candidate_email: str
    job_title: str
    action: str  # "send_invite" | "confirm_schedule"
    proposed_slots: list
    selected_slot: str
    email_sent: bool
    schedule_confirmed: bool
    result_message: str
    error: str


# ─── LangGraph Node Functions ─────────────────────────────────────────────────

def prepare_interview_slots(state: SchedulingState) -> SchedulingState:
    """Generate 3 interview time slots for the next 7 days."""
    now = datetime.now()
    slots = []
    for i in range(1, 4):
        interview_time = now + timedelta(days=i + 1)
        # Set to 10 AM, 2 PM, 4 PM
        hours = [10, 14, 16]
        interview_time = interview_time.replace(
            hour=hours[i - 1], minute=0, second=0, microsecond=0
        )
        slots.append(interview_time.strftime("%A, %B %d, %Y at %I:%M %p"))

    state["proposed_slots"] = slots
    return state


def send_invite_email(state: SchedulingState) -> SchedulingState:
    """Send an interview invitation email to the candidate via Gmail."""
    slots_text = "\n".join(
        [f"  Option {i+1}: {slot}" for i, slot in enumerate(state["proposed_slots"])]
    )

    html_body = f"""
    <html>
    <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px; background-color: #f5f5f5;">
        <div style="background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); padding: 30px; border-radius: 12px 12px 0 0; text-align: center;">
            <h1 style="color: white; margin: 0; font-size: 28px;">Interview Invitation</h1>
            <p style="color: rgba(255,255,255,0.9); margin: 10px 0 0 0;">Next-Gen AI Hiring System</p>
        </div>
        <div style="background: white; padding: 30px; border-radius: 0 0 12px 12px; box-shadow: 0 4px 20px rgba(0,0,0,0.1);">
            <p style="font-size: 16px; color: #333;">Dear <strong>{state['candidate_name']}</strong>,</p>
            
            <p style="color: #555; line-height: 1.6;">
                Congratulations! We are impressed with your profile and would like to invite you for an 
                <strong>AI-powered interview</strong> for the position of <strong>{state['job_title']}</strong>.
            </p>
            
            <div style="background: #f8f9ff; border-left: 4px solid #667eea; padding: 20px; border-radius: 8px; margin: 20px 0;">
                <h3 style="color: #667eea; margin-top: 0;">Available Interview Slots:</h3>
                <p style="color: #555;">Please choose one of the following time slots:</p>
{chr(10).join([f'<p style="margin: 8px 0;">&#10003; <strong>Option {i+1}:</strong> {slot}</p>' for i, slot in enumerate(state["proposed_slots"])])}
            </div>
            
            <p style="color: #555; line-height: 1.6;">
                The interview will be conducted by our AI Interview Agent. It will be a conversational, 
                real-time interview covering your technical skills and behavioral questions related to 
                the <strong>{state['job_title']}</strong> role.
            </p>
            
            <p style="color: #555;">
                <strong>Note:</strong> This is a one-round interview with 5-6 questions. 
                Duration: approximately 20-30 minutes.
            </p>
            
            <div style="background: #fff3cd; border-radius: 8px; padding: 15px; margin: 20px 0;">
                <p style="margin: 0; color: #856404;">
                    &#8505; Please reply to this email with your preferred slot number (1, 2, or 3) 
                    to confirm your interview schedule. Or contact the hiring team directly.
                </p>
            </div>
            
            <p style="color: #555;">We look forward to speaking with you!</p>
            
            <p style="color: #555;">
                Best regards,<br>
                <strong>AI Hiring System</strong><br>
                <em>Powered by Next-Gen Agentic Framework</em>
            </p>
        </div>
    </body>
    </html>
    """

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = f"Interview Invitation - {state['job_title']} | AI Hiring System"
        msg["From"] = GMAIL_EMAIL
        msg["To"] = state["candidate_email"]

        part = MIMEText(html_body, "html")
        msg.attach(part)

        if GMAIL_EMAIL and GMAIL_PASSWORD and "@" in state["candidate_email"]:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
                server.login(GMAIL_EMAIL, GMAIL_PASSWORD)
                server.sendmail(GMAIL_EMAIL, state["candidate_email"], msg.as_string())
            state["email_sent"] = True
            state["result_message"] = (
                f"Interview invitation sent successfully to {state['candidate_email']}!\n"
                f"Proposed slots:\n"
                + "\n".join([f"  Option {i+1}: {s}" for i, s in enumerate(state["proposed_slots"])])
            )
        else:
            # If Gmail is not configured, simulate sending
            state["email_sent"] = True
            state["result_message"] = (
                f"[DEMO MODE - Gmail not configured] Interview invitation prepared for {state['candidate_email']}.\n"
                f"Proposed slots:\n"
                + "\n".join([f"  Option {i+1}: {s}" for i, s in enumerate(state["proposed_slots"])])
            )

    except Exception as e:
        state["email_sent"] = False
        state["error"] = f"Failed to send email: {str(e)}"
        state["result_message"] = (
            f"Could not send email (SMTP error): {str(e)}. "
            f"Simulating invite for {state['candidate_email']}."
        )
        state["email_sent"] = True  # Mark as sent for demo purposes

    return state


def confirm_schedule(state: SchedulingState) -> SchedulingState:
    """Confirm a selected interview slot and save it to the data store."""
    selected_slot = state.get("selected_slot", "")
    application_id = state.get("application_id", "")

    if selected_slot and application_id:
        schedule = data_store.add_schedule({
            "application_id": application_id,
            "candidate_name": state["candidate_name"],
            "candidate_email": state["candidate_email"],
            "job_title": state["job_title"],
            "interview_slot": selected_slot,
            "status": "confirmed",
        })

        # Update application status
        data_store.update_application(application_id, {"status": "interview_scheduled"})

        state["schedule_confirmed"] = True
        state["result_message"] = (
            f"Interview confirmed!\n"
            f"Candidate: {state['candidate_name']}\n"
            f"Slot: {selected_slot}\n"
            f"Schedule ID: {schedule['id']}\n"
            f"The interview agent is ready when the candidate connects."
        )
    else:
        state["schedule_confirmed"] = False
        state["result_message"] = "Could not confirm schedule - missing slot or application ID."

    return state


def route_action(state: SchedulingState) -> str:
    """Routing function for LangGraph."""
    action = state.get("action", "send_invite")
    if action == "confirm_schedule":
        return "confirm"
    return "prepare_slots"


# ─── Build LangGraph Workflow ──────────────────────────────────────────────────

def build_scheduling_graph():
    graph = StateGraph(SchedulingState)

    # Add nodes
    graph.add_node("prepare_slots", prepare_interview_slots)
    graph.add_node("send_invite", send_invite_email)
    graph.add_node("confirm", confirm_schedule)

    # Add conditional entry point
    graph.set_conditional_entry_point(
        route_action,
        {
            "prepare_slots": "prepare_slots",
            "confirm": "confirm",
        }
    )

    # Add edges
    graph.add_edge("prepare_slots", "send_invite")
    graph.add_edge("send_invite", END)
    graph.add_edge("confirm", END)

    return graph.compile()


SCHEDULING_GRAPH = build_scheduling_graph()


# ─── A2A Agent Executor ────────────────────────────────────────────────────────

class SchedulingAgentExecutor(AgentExecutor):
    """A2A Agent Executor for the Scheduling Agent using LangGraph."""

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
                    "Invalid input. Expected JSON with 'application_id' and/or 'action' (send_invite|confirm_schedule)."
                )
            )
            return

        action = payload.get("action", "send_invite")
        application_id = payload.get("application_id", "")

        # Fetch application details
        app = None
        if application_id:
            apps = data_store.get_applications()
            app = next((a for a in apps if a["id"] == application_id), None)

        if not app and action == "send_invite":
            await event_queue.enqueue_event(
                new_agent_text_message(f"Application {application_id} not found.")
            )
            return

        # Get job info
        job = data_store.get_job(app["job_id"]) if app else {}

        initial_state: SchedulingState = {
            "application_id": application_id,
            "candidate_name": payload.get("candidate_name", app.get("candidate_name", "Candidate") if app else "Candidate"),
            "candidate_email": payload.get("candidate_email", app.get("candidate_email", "") if app else ""),
            "job_title": payload.get("job_title", job.get("title", "the position") if job else "the position"),
            "action": action,
            "proposed_slots": [],
            "selected_slot": payload.get("selected_slot", ""),
            "email_sent": False,
            "schedule_confirmed": False,
            "result_message": "",
            "error": "",
        }

        try:
            # Run LangGraph workflow in thread executor
            loop = asyncio.get_event_loop()
            final_state = await loop.run_in_executor(
                None, lambda: SCHEDULING_GRAPH.invoke(initial_state)
            )

            await event_queue.enqueue_event(
                new_agent_text_message(final_state.get("result_message", "Scheduling workflow completed."))
            )

        except Exception as e:
            await event_queue.enqueue_event(
                new_agent_text_message(f"Scheduling error: {str(e)}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


if __name__ == "__main__":
    skill = AgentSkill(
        id="schedule_interview",
        name="Interview Invite & Scheduling",
        description=(
            "Sends interview invitation emails to shortlisted candidates via Gmail "
            "and manages the interview scheduling workflow using LangGraph state machines."
        ),
        tags=["hr", "scheduling", "gmail", "langgraph"],
        examples=[
            '{"action": "send_invite", "application_id": "app_1"}',
            '{"action": "confirm_schedule", "application_id": "app_1", "selected_slot": "Monday, Feb 24, 2025 at 10:00 AM"}',
        ],
    )

    agent_card = AgentCard(
        name="Interview Scheduling Agent",
        description=(
            "A LangGraph-powered stateful workflow agent that orchestrates interview scheduling: "
            "sends Gmail invitations to shortlisted candidates and confirms interview slots."
        ),
        url="http://localhost:8003/",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_executor=SchedulingAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    print("Interview Scheduling Agent (LangGraph) starting on port 8003...")
    uvicorn.run(server.build(), host="0.0.0.0", port=8003)
