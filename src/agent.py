#!/usr/bin/env python3
"""
DroneAgent: LangChain-based agent for drone security analysis.
Uses Groq LLM for tool-calling, with keyword fallback router for offline mode.
"""

import os
import re
from pathlib import Path
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool

# Load environment variables from project root (.env file)
base = Path(__file__).resolve().parent.parent
load_dotenv(str(base / ".env"))

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")

# Import ContextMemory from context module
from context import ContextMemory


# ---------- Tool definitions ----------

@tool
def search_by_object(obj: str) -> str:
    """Search frames by object type (truck, car, van, person)."""
    from tools import search_by_object as sb_obj
    return sb_obj(obj)


@tool
def search_by_time(start: str, end: str) -> str:
    """Search frames by time range."""
    from tools import search_by_time as sb_time
    return sb_time(start, end)


@tool
def search_by_meaning(query: str, n: int = 5) -> str:
    """Semantic search for frames matching a query."""
    from tools import search_by_meaning as sb_meaning
    return sb_meaning(query, n)


@tool
def get_alerts(severity: str = None) -> str:
    """Return alerts, optionally filtered by severity."""
    from tools import get_alerts as ga
    return ga(severity)


@tool
def vehicle_report() -> str:
    """Report vehicles with descriptive names."""
    from tools import vehicle_report as vr
    return vr()


@tool
def summarize_day() -> str:
    """One-sentence day summary."""
    from tools import summarize_day as sd
    return sd()


TOOLS = [search_by_object, search_by_time, search_by_meaning,
         get_alerts, vehicle_report, summarize_day]


# ---------- Keyword Router (fallback) ----------

KEYWORD_MAP = {
    "truck": "vehicle_report",
    "vehicle": "vehicle_report",
    "car": "vehicle_report",
    "van": "vehicle_report",
    "night": "night_mode",
    "suspicious": "suspicious_mode",
    "intruder": "intruder_mode",
    "gate": "gate_mode",
    "summary": "summarize_day",
    "summarize": "summarize_day",
    "day": "summarize_day",
    "alert": "get_alerts",
}


def keyword_router(query: str) -> str:
    """
    Fallback router that matches keywords to tool functions.
    Returns plain text ending with Recommendation:.
    """
    from tools import (
        vehicle_report,
        get_alerts,
        search_by_meaning,
        summarize_day,
    )

    q_lower = query.lower()
    # Check exact keyword matches first
    for keyword, func_name in KEYWORD_MAP.items():
        if keyword in q_lower:
            if func_name == "vehicle_report":
                result = vehicle_report()
            elif func_name == "get_alerts":
                result = get_alerts()
            elif func_name == "summarize_day":
                result = summarize_day()
            elif func_name == "night_mode":
                result = get_alerts("HIGH") + " | " + search_by_meaning("night activity")
            elif func_name == "suspicious_mode":
                result = get_alerts() + " | " + search_by_meaning("suspicious")
            elif func_name == "intruder_mode":
                result = get_alerts("HIGH") + " | " + search_by_meaning("intruder")
            elif func_name == "gate_mode":
                result = get_alerts() + " | " + search_by_meaning("gate")
            else:
                result = "No matching records."
            return result + "\nRecommendation: Check the drone logs regularly for new alerts."

    # Default: semantic search
    result = search_by_meaning(q_lower)
    return result + "\nRecommendation: Review the semantic search results for relevant frames."


# ---------- DroneAgent ----------

class DroneAgent:
    """
    Drone security analyst agent.
    - online: uses Groq LLM with tool-calling
    - offline: uses keyword router fallback
    """

    def __init__(self, offline: bool = False):
        self.offline = offline
        self.ctx = ContextMemory()
        self.llm = None
        if not offline and GROQ_API_KEY:
            try:
                # Use LangChain's RunnableWithTools for proper tool-calling
                from langchain_core.runnables import RunnableLambda
                self.llm = ChatGroq(
                    api_key=GROQ_API_KEY,
                    model=GROQ_MODEL,
                    temperature=0.0,
                    model_kwargs={"tools": [t.dict() for t in TOOLS], "tool_choice": "auto"},
                )
            except Exception:
                self.offline = True

    def ask(self, question: str) -> str:
        """
        Answer a question using tools + LLM (online) or keyword router (offline).
        After each answer, store the turn in ContextMemory.
        Include ContextMemory.as_text() in the prompt for follow-up context.
        """
        if self.offline:
            answer = keyword_router(question)
        else:
            try:
                # Build a prompt with conversation context
                context = self.ctx.as_text()
                prompt = f"""You are a drone security analyst assistant.

Available tools:
- search_by_object(obj): search frames by object type
- search_by_time(start, end): search frames by time range
- search_by_meaning(query, n=5): semantic search
- get_alerts(severity=None): return alerts by severity
- vehicle_report(): report vehicles with descriptive names
- summarize_day(): one-sentence day summary

Conversation context:
{context}

User question: {question}

Please respond in plain text, ending with a "Recommendation:" line."""

                response = self.llm([HumanMessage(content=prompt)])
                result = response.content if hasattr(response, "content") else str(response)

                # Check if LLM returned a tool call
                if hasattr(response, 'additional_kwargs') and 'tool_calls' in response.additional_kwargs:
                    # Handle tool calls (not fully implemented, fallback to keyword router)
                    answer = keyword_router(question)
                else:
                    answer = result
                    if "Recommendation:" not in answer:
                        answer += f"\nRecommendation: Review the analysis results for further action."
            except Exception:
                # Fallback to offline router on any API error
                self.offline = True
                answer = keyword_router(question)

        # Store turn
        self.ctx.add_turn(question, answer)

        if self.offline:
            return "(offline mode) " + answer
        return answer