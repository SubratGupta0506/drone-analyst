#!/usr/bin/env python3
"""
DroneAgent: LangChain-based agent for drone security analysis.
Uses Groq LLM for tool-calling, with keyword fallback router for offline mode.
"""

import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, AIMessage
from langchain.tools import tool

# Load environment variables
load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL", "mixtral-8x7b-32768")


# ---------- Context Memory ----------

class ContextMemory:
    """
    Simple in-memory conversation context (mirrors src.context.ContextMemory
    semantics without the DB dependency for the agent bootstrap).
    """

    def __init__(self):
        self.turns: list[dict] = []  # [{question, answer}, ...]

    def add_turn(self, question: str, answer: str) -> None:
        self.turns.append({"question": question, "answer": answer})
        if len(self.turns) > 6:
            # Compress older turns (simple summary)
            old = self.turns.pop(0)
            times = []
            for t in [old["question"], old["answer"]]:
                import re
                times.extend(re.findall(r"\b\d{2}:\d{2}\b", t))
            summary = f"earlier Q/A with times: {', '.join(times[:3])}"
            self.turns.append({"question": summary, "answer": ""})

    def as_text(self) -> str:
        if not self.turns:
            return ""
        lines = []
        for i, t in enumerate(self.turns[-4:], 1):
            q = t["question"][:80].replace("\n", " ").strip()
            a = t["answer"][:80].replace("\n", " ").strip()
            lines.append(f"Turn {i}: Q: {q} | A: {a}")
        return "\n".join(lines)


# ---------- Tool wrappers (plain Python, matching src.tools.py signatures) ----------

def search_by_object(obj: str) -> str:
    """From src.tools.py: search frames by object type."""
    from pathlib import Path
    from database import FrameDB

    obj_lower = obj.lower().strip()
    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    db = FrameDB(str(db_path))
    rows = db.by_object(obj_lower)
    db.close()
    if not rows:
        return "No matching records."
    lines = [f"{r['time']} {r['location']}: {r['description']}" for r in rows]
    return "\n".join(lines)


def search_by_time(start: str, end: str) -> str:
    """From src.tools.py: search frames by time range."""
    from pathlib import Path
    from database import FrameDB

    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    db = FrameDB(str(db_path))
    rows = db.by_time(start, end)
    db.close()
    if not rows:
        return "No matching records."
    lines = [f"{r['time']} {r['location']}: {r['description']}" for r in rows]
    return "\n".join(lines)


def search_by_meaning(query: str, n: int = 5) -> str:
    """From src.tools.py: semantic search."""
    from pathlib import Path
    from semantic_index import SemanticIndex

    base = Path(__file__).resolve().parent.parent
    chroma_path = base / "data" / "chroma"
    sem_idx = SemanticIndex(str(chroma_path), daypart_tag=True)
    results = sem_idx.semantic_search(query, k=n)
    sem_idx.client.close()
    if not results:
        return "No matching records."
    lines = []
    for r in results:
        time = r["metadata"]["time"]
        location = r["metadata"]["location"]
        doc = r["document"]
        lines.append(f"{time} {location}: {doc[:80]}")
    return "\n".join(lines)


def get_alerts(severity: str | None = None) -> str:
    """From src.tools.py: return one line per alert."""
    from pathlib import Path
    from database import FrameDB

    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    db = FrameDB(str(db_path))
    rows = db.get_alerts(severity)
    db.close()
    if not rows:
        return "No matching records."
    lines = [f"{r['time']} {r['severity']} {r['rule']}: {r['message']}" for r in rows]
    return "\n".join(lines)


def vehicle_report() -> str:
    """From src.tools.py: report vehicles with descriptive names."""
    from pathlib import Path
    from database import FrameDB
    from context import build_vehicle_name

    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    db = FrameDB(str(db_path))

    vehicle_types = ["truck", "van", "car"]
    vehicle_data = {}  # descriptive_name -> {"times": set}

    for vtype in vehicle_types:
        rows = db.get_objects_by_type(vtype)
        for row in rows:
            desc_name = build_vehicle_name(row)
            t = row["time"]
            if desc_name not in vehicle_data:
                vehicle_data[desc_name] = set()
            vehicle_data[desc_name].add(t)

    db.close()
    if not vehicle_data:
        return "No matching records."

    lines = []
    for desc_name in sorted(vehicle_data.keys()):
        times = sorted(vehicle_data[desc_name])
        times_str = ", ".join(times)
        lines.append(f"{desc_name}: seen at {times_str}")
    return "\n".join(lines)


def summarize_day() -> str:
    """From src.tools.py: one-sentence day summary."""
    from pathlib import Path
    from database import FrameDB

    base = Path(__file__).resolve().parent.parent
    db_path = base / "data" / "drone.db"
    db = FrameDB(str(db_path))

    frame_count = db.frame_count()
    alert_rows = db.get_alerts()
    high_count = sum(1 for r in alert_rows if r["severity"] == "HIGH")
    medium_count = sum(1 for r in alert_rows if r["severity"] == "MEDIUM")
    low_count = sum(1 for r in alert_rows if r["severity"] == "LOW")

    most_serious = None
    order = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    for row in alert_rows:
        if most_serious is None or order.get(row["severity"], 0) > order.get(most_serious["severity"], 0):
            most_serious = row

    vehicle_types = set()
    for vtype in ["truck", "van", "car"]:
        if db.by_object(vtype):
            vehicle_types.add(vtype)
    person_rows = db.by_object("person")
    if person_rows:
        vehicle_types.add("person")

    db.close()

    if frame_count == 0 and not vehicle_types and high_count == 0 and medium_count == 0 and low_count == 0:
        return "No matching records."

    alert_parts = []
    if high_count > 0:
        alert_parts.append(f"{high_count} HIGH")
    if medium_count > 0:
        alert_parts.append(f"{medium_count} MEDIUM")
    if low_count > 0:
        alert_parts.append(f"{low_count} LOW")
    alert_str = ", ".join(alert_parts) if alert_parts else "0 alerts"

    vtype_str = ", ".join(sorted(vehicle_types)) if vehicle_types else "no vehicles"
    ser_str = f"{most_serious['time']} {most_serious['rule']} ({most_serious['severity']})" if most_serious else "no alerts"

    sentence = f"Today: {frame_count} frames, {vtype_str}, {alert_str}, most serious: {ser_str}."
    return sentence


# ---------- Keyword Router (fallback) ----------

KEYWORD_MAP = {
    "truck": vehicle_report,
    "vehicle": vehicle_report,
    "car": vehicle_report,
    "van": vehicle_report,
    "night": lambda: get_alerts("HIGH") + " | " + search_by_meaning("night activity"),
    "suspicious": lambda: get_alerts() + " | " + search_by_meaning("suspicious"),
    "intruder": lambda: get_alerts("HIGH") + " | " + search_by_meaning("intruder"),
    "gate": lambda: get_alerts() + " | " + search_by_meaning("gate"),
    "summary": summarize_day,
    "summarize": summarize_day,
    "day": summarize_day,
    "alert": get_alerts,
}


def keyword_router(query: str) -> str:
    """
    Fallback router that matches keywords to tool functions.
    Returns plain text ending with Recommendation:.
    """
    q_lower = query.lower()
    # Check exact keyword matches first
    for keyword, func in KEYWORD_MAP.items():
        if keyword in q_lower:
            result = func()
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
                self.llm = ChatGroq(
                    api_key=GROQ_API_KEY,
                    model=GROQ_MODEL,
                    temperature=0.0,
                )
            except Exception:
                self.offline = True

    def ask(self, question: str) -> str:
        """
        Answer a question using tools + LLM (online) or keyword router (offline).
        After each answer, store the turn in ContextMemory.
        Include ContextMemory.as_text() in the prompt for follow-up context.
        """
        # Store the question first (answer will follow)
        # We'll add the turn after we get the answer

        if self.offline:
            answer = keyword_router(question)
            prefix = "(offline mode) "
        else:
            try:
                # Build a prompt with tools description and conversation context
                tools_desc = """
Available tools:
- search_by_object(obj): search frames by object type
- search_by_time(start, end): search frames by time range
- search_by_meaning(query, n=5): semantic search top-n frames
- get_alerts(severity=None): return alerts by severity
- vehicle_report(): report vehicles with descriptive names
- summarize_day(): one-sentence day summary

Respond in plain text. End your answer with a "Recommendation:" line.
"""
                prompt = (
                    f"{tools_desc}\n\n"
                    f"{self.ctx.as_text()}\n\n"
                    f"User question: {question}\n\n"
                    f"Answer:"
                )
                response = self.llm([HumanMessage(content=prompt)])
                answer = response.content if hasattr(response, "content") else str(response)
                # Ensure Recommendation: is present
                if "Recommendation:" not in answer:
                    answer += f"\nRecommendation: Review the analysis results for further action."
                prefix = ""
            except Exception:
                # Fallback to offline router on any API error
                self.offline = True
                answer = "(offline mode) " + keyword_router(question)
                prefix = "(offline mode) "

        # Store turn
        self.ctx.add_turn(question, answer)

        return prefix + answer
