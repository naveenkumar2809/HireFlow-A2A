"""
Agent 1: Job Posting Agent
Framework: LangChain
Port: 8001

Uses LangChain + OpenAI LLM to transform raw user prompts into structured,
professional job descriptions. Posts them to the shared data store.
"""

import asyncio
import os
import sys
import json

# Add the parent directory (hiring_system) to path for shared imports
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
    Message,
    Role,
    TextPart,
    Part,
)
from a2a.utils import new_agent_text_message

# Load environment variables
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", ".env"))

# Shared data store path manipulation
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from shared import data_store


JOB_DESCRIPTION_PROMPT = ChatPromptTemplate.from_messages([
    (
        "system",
        """You are an expert HR recruiter and job description writer. 
        Your task is to convert a rough user input into a detailed, professional job description.
        
        Return a JSON object with the following fields:
        - title: Job title
        - department: Department/Team
        - location: Location (Remote/Hybrid/On-site, City)
        - job_type: Full-time/Part-time/Contract
        - experience_required: Years of experience required
        - salary_range: Salary range (e.g., "$80,000 - $120,000")
        - about_role: 2-3 sentence description of the role
        - responsibilities: List of 6-8 key responsibilities
        - required_skills: List of 5-8 required technical/soft skills
        - preferred_skills: List of 3-5 nice-to-have skills
        - benefits: List of 4-6 company benefits
        - application_deadline: Application deadline (30 days from now)
        
        Return ONLY valid JSON, no markdown, no explanation."""
    ),
    (
        "human",
        "Convert this into a job description: {user_input}"
    )
])


def create_langchain_chain():
    llm = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.3,
        api_key=os.getenv("OPENAI_API_KEY"),
    )
    chain = JOB_DESCRIPTION_PROMPT | llm | StrOutputParser()
    return chain


class JobPostingAgent:
    """LangChain-powered Job Posting Agent."""

    def __init__(self):
        self.chain = create_langchain_chain()

    async def generate_job_description(self, user_input: str) -> dict:
        """Use LangChain + OpenAI to generate a structured job description."""
        try:
            raw_output = await self.chain.ainvoke({"user_input": user_input})
            # Clean up markdown code blocks if present
            raw_output = raw_output.strip().strip("```json").strip("```").strip()
            job_data = json.loads(raw_output)
            return job_data
        except json.JSONDecodeError:
            # Fallback: try to extract JSON from the output
            import re
            match = re.search(r'\{.*\}', raw_output, re.DOTALL)
            if match:
                return json.loads(match.group())
            raise ValueError(f"Could not parse LLM output as JSON: {raw_output}")

    async def post_job(self, user_input: str) -> dict:
        """Generate and post a job description."""
        job_data = await self.generate_job_description(user_input)
        # Add to shared data store
        saved_job = data_store.add_job(job_data)
        return saved_job


class JobPostingAgentExecutor(AgentExecutor):
    """A2A Agent Executor for the Job Posting Agent using LangChain."""

    def __init__(self):
        self.agent = JobPostingAgent()

    async def execute(
        self,
        context: RequestContext,
        event_queue: EventQueue,
    ) -> None:
        # Extract user message from context
        user_message = ""
        if context.message and context.message.parts:
            for part in context.message.parts:
                if hasattr(part, 'root') and hasattr(part.root, 'text'):
                    user_message += part.root.text
                elif hasattr(part, 'text'):
                    user_message += part.text

        if not user_message:
            await event_queue.enqueue_event(
                new_agent_text_message("Please provide a job description prompt.")
            )
            return

        try:
            # Generate and post the job
            saved_job = await self.agent.post_job(user_message)

            response = (
                f"Job posted successfully!\n\n"
                f"**Job ID:** {saved_job['id']}\n"
                f"**Title:** {saved_job.get('title', 'N/A')}\n"
                f"**Department:** {saved_job.get('department', 'N/A')}\n"
                f"**Location:** {saved_job.get('location', 'N/A')}\n"
                f"**Experience:** {saved_job.get('experience_required', 'N/A')}\n"
                f"**Salary:** {saved_job.get('salary_range', 'N/A')}\n\n"
                f"**About the Role:**\n{saved_job.get('about_role', '')}\n\n"
                f"**Key Responsibilities:**\n" +
                "\n".join([f"- {r}" for r in saved_job.get("responsibilities", [])]) +
                f"\n\n**Required Skills:** {', '.join(saved_job.get('required_skills', []))}\n\n"
                f"The job is now live on the portal. Candidates can apply!"
            )

            await event_queue.enqueue_event(new_agent_text_message(response))

        except Exception as e:
            await event_queue.enqueue_event(
                new_agent_text_message(f"Error posting job: {str(e)}")
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise Exception("cancel not supported")


if __name__ == "__main__":
    skill = AgentSkill(
        id="post_job",
        name="Post Job Description",
        description="Converts a raw prompt into a structured job description and posts it to the job board",
        tags=["hr", "recruitment", "job-posting", "langchain"],
        examples=[
            "Post a job for a senior Python developer with 5 years experience",
            "Create a job posting for a Data Scientist in the AI team",
        ],
    )

    agent_card = AgentCard(
        name="Job Posting Agent",
        description=(
            "An LLM-powered agent (using LangChain) that transforms rough user prompts "
            "into professional, structured job descriptions and publishes them to the job board."
        ),
        url="http://localhost:8001/",
        version="1.0.0",
        default_input_modes=["text"],
        default_output_modes=["text"],
        capabilities=AgentCapabilities(streaming=False),
        skills=[skill],
    )

    request_handler = DefaultRequestHandler(
        agent_executor=JobPostingAgentExecutor(),
        task_store=InMemoryTaskStore(),
    )

    server = A2AStarletteApplication(
        agent_card=agent_card,
        http_handler=request_handler,
    )

    print("Job Posting Agent (LangChain) starting on port 8001...")
    uvicorn.run(server.build(), host="0.0.0.0", port=8001)
