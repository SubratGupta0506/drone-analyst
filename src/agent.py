
#!/usr/bin/env python3
"""
DroneAgent: LangChain-based agent for drone security analysis.

Online mode:
    Groq selects and executes tools, then answers using their results.

Offline mode:
    Uses the existing keyword router without requiring an API key.
"""

import os
from alerts import CONFIG
from pathlib import Path

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import (
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.tools import tool

from context import ContextMemory


# ---------- Configuration ----------

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(str(BASE_DIR / ".env"))

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")

MAX_TOOL_ROUNDS = 5


# ---------- Tool definitions ----------

@tool
def search_by_object(obj: str) -> str:
    """Search frames by object type: truck, car, van, or person."""
    from tools import search_by_object as search
    return search(obj)


@tool
def search_by_time(start: str, end: str) -> str:
    """Search frames between start and end times in HH:MM format."""
    from tools import search_by_time as search
    return search(start, end)


@tool
def search_by_meaning(query: str, n: int = 5) -> str:
    """Find frames by semantic meaning, such as suspicious activity."""
    from tools import search_by_meaning as search
    return search(query, n)


@tool
def get_alerts(severity: str = None) -> str:
    """Retrieve alerts, optionally filtered by severity."""
    from tools import get_alerts as search
    return search(severity)


@tool
def vehicle_report() -> str:
    """Return all vehicles and their recorded sighting times."""
    from tools import vehicle_report as report
    return report()


@tool
def summarize_day() -> str:
    """Return a one-sentence summary of the day's drone activity."""
    from tools import summarize_day as summary
    return summary()


TOOLS = [
    search_by_object,
    search_by_time,
    search_by_meaning,
    get_alerts,
    vehicle_report,
    summarize_day,
]

# Maps tool names to their actual Python functions.
TOOL_MAP = {tool.name: tool for tool in TOOLS}


# ---------- Offline fallback ----------

KEYWORD_MAP = {
    "truck": "vehicle_report",
    "vehicle": "vehicle_report",
    "vehicles": "vehicle_report",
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
    """Answer common questions using Python tools without an LLM."""

    from tools import (
        vehicle_report as get_vehicles,
        get_alerts as get_alerts_data,
        search_by_meaning,
        summarize_day as get_summary,
    )

    q_lower = query.lower()

    for keyword, func_name in KEYWORD_MAP.items():
        if keyword not in q_lower:
            continue

        if func_name == "vehicle_report":
            result = get_vehicles()

        elif func_name == "get_alerts":
            result = get_alerts_data()

        elif func_name == "summarize_day":
            result = get_summary()

        elif func_name == "night_mode":
            result = (
                get_alerts_data("HIGH")
                + "\n"
                + search_by_meaning("night activity")
            )

        elif func_name == "suspicious_mode":
            result = (
                get_alerts_data()
                + "\n"
                + search_by_meaning("suspicious activity")
            )

        elif func_name == "intruder_mode":
            result = (
                get_alerts_data("HIGH")
                + "\n"
                + search_by_meaning("intruder")
            )

        elif func_name == "gate_mode":
            result = (
                get_alerts_data()
                + "\n"
                + search_by_meaning("gate")
            )

        else:
            result = "No matching records."

        return (
            result
            + "\nRecommendation: Check the drone logs regularly "
            "for new alerts."
        )

    result = search_by_meaning(q_lower)

    return (
        result
        + "\nRecommendation: Review the semantic search results "
        "for relevant frames."
    )


# ---------- DroneAgent ----------

class DroneAgent:
    """
    Drone security analyst.

    Online: Groq + actual Python tool execution.
    Offline: Python keyword router.

    Conversation turns are retained in ContextMemory.
    """

    def __init__(self, offline: bool = False):
        self.offline = offline
        self.ctx = ContextMemory()
        try:
            self.ctx.build_from_db()   # day facts, alerts, vehicle sightings
        except Exception as exc:
            print(f"Could not load day context: {exc}")
        self.llm = None
        self.chat_model = None

        if not offline and GROQ_API_KEY:
            try:
                self.llm = ChatGroq(
                    api_key=GROQ_API_KEY,
                    model=GROQ_MODEL,
                    temperature=0.0,
                )

                # Register tools with LangChain.
                # Groq can now request their execution.
                self.chat_model = self.llm.bind_tools(
                    TOOLS,
                    tool_choice="auto",
                )

            except Exception as exc:
                print(f"Could not initialize Groq: {exc}")
                self.offline = True

        elif not offline:
            print("GROQ_API_KEY not found. Using offline mode.")
            self.offline = True

    def _run_online(self, question: str) -> str:
        """
        Execute the complete tool-calling cycle.

        1. Ask Groq what information it needs.
        2. Execute requested Python tools.
        3. Return tool results to Groq.
        4. Continue until Groq provides a final answer.
        """

        system_prompt = SystemMessage(
            content=(
                "You are a Drone Security Analyst. "
                "Answer questions using the available tools. "
                "Drone data is simulated. "
                f"In this system night means {CONFIG['night_start']} to "
                f"{CONFIG['night_end']}; never use another window, and for "
                "night searches call search_by_time with those two times. "
                "For questions about vehicles, sightings, alerts, "
                "or events, retrieve the actual records before answering. "
                "Never invent counts, events, timestamps, or locations. "
                "If a tool returns 'No matching records.', report that "
                "no matching records were found. "
                "Use previous conversation context when relevant, "
                "but retrieve fresh records when the question requires it. "
                "Answer in plain text and finish with a "
                "'Recommendation:' line."
            )
        )

        context = self.ctx.as_text()

        messages = [
            system_prompt,
            HumanMessage(
                content=(
                    f"Previous conversation context:\n{context}\n\n"
                    f"User question: {question}"
                )
            ),
        ]

        for _ in range(MAX_TOOL_ROUNDS):

            # Ask Groq to answer or request tool execution.
            response = self.chat_model.invoke(messages)

            # Save the model response so its tool calls remain
            # in the conversation history.
            messages.append(response)

            tool_calls = getattr(response, "tool_calls", [])

            # No tool requested: this is the final answer.
            if not tool_calls:
                answer = response.content

                # Some models return structured content blocks.
                if isinstance(answer, list):
                    answer = "\n".join(
                        str(block.get("text", ""))
                        if isinstance(block, dict)
                        else str(block)
                        for block in answer
                    )

                answer = str(answer).strip()

                if not answer:
                    return (
                        "The model returned an empty response.\n"
                        "Recommendation: Review the question and try again."
                    )

                if "Recommendation:" not in answer:
                    answer += (
                        "\nRecommendation: Review the retrieved "
                        "records for further action."
                    )

                return answer

            # Execute every requested tool.
            for call in tool_calls:
                tool_name = call["name"]
                tool_args = call.get("args", {})
                tool_call_id = call["id"]

                selected_tool = TOOL_MAP.get(tool_name)

                if selected_tool is None:
                    tool_result = (
                        f"Unknown tool requested: {tool_name}"
                    )

                else:
                    try:
                        # This is the actual Python tool execution.
                        tool_result = selected_tool.invoke(tool_args)

                    except Exception as exc:
                        tool_result = (
                            f"Tool {tool_name} failed: {exc}"
                        )

                # Send the real tool result back to Groq.
                messages.append(
                    ToolMessage(
                        content=str(tool_result),
                        tool_call_id=tool_call_id,
                    )
                )

        raise RuntimeError(
            f"Agent exceeded {MAX_TOOL_ROUNDS} tool-calling rounds."
        )

    def ask(self, question: str) -> str:
        """Answer a question and store the conversation turn."""

        question = question.strip()

        if not question:
            return "Please enter a question."

        if self.offline:
            answer = keyword_router(question)

        else:
            try:
                answer = self._run_online(question)

            except Exception as exc:
                # Keep the existing fallback behavior.
                # Show why online execution failed.
                print(f"\nOnline agent error: {exc}")
                print("Switching to offline mode.")

                self.offline = True
                answer = keyword_router(question)

        self.ctx.add_turn(question, answer)

        if self.offline:
            return "(offline mode) " + answer

        return answer
