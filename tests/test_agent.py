"""Tests for DroneAgent, tools and ContextMemory. No network: a fake LLM replaces Groq."""
import os
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage, ToolMessage

import tools
from agent import DroneAgent, keyword_router
from alerts import AlertEngine
from context import ContextMemory
from database import FrameDB
from pipeline import extract_objects, load_frames

ROOT = Path(__file__).resolve().parent.parent
REAL_DB = ROOT / "data" / "drone.db"

needs_db = pytest.mark.skipif(
    not REAL_DB.exists(), reason="run python src/main.py first to build data/drone.db"
)


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """Blank the Groq key for every test except the live one."""
    if request.node.get_closest_marker("live"):
        return
    monkeypatch.setattr("agent.GROQ_API_KEY", None)


class FakeChatModel:
    """Stands in for the Groq model: asks for one tool, then gives a final answer."""

    def __init__(self, tool_name="vehicle_report", args=None,
                 final="Vehicles listed. Recommendation: review the records."):
        self.tool_name = tool_name
        self.args = args or {}
        self.final = final
        self.calls = []

    def invoke(self, messages):
        self.calls.append(list(messages))
        if any(isinstance(m, ToolMessage) for m in messages):
            return AIMessage(content=self.final)
        return AIMessage(content="", tool_calls=[
            {"name": self.tool_name, "args": self.args, "id": "call_1", "type": "tool_call"}
        ])


def online_agent(fake):
    agent = DroneAgent(offline=True)
    agent.offline = False
    agent.chat_model = fake
    return agent


# ---------------------------------------------------------------- tools (real DB, read only)

@needs_db
def test_tool_search_by_object_truck_lines():
    """search_by_object('truck') lists the Blue Ford F150 at 12:00 and 17:30"""
    out = tools.search_by_object("truck")
    assert "12:00" in out and "17:30" in out


@needs_db
def test_tool_search_by_time_range():
    """search_by_time('00:00','01:00') starts 00:01, 00:06, 00:11 and stays inside the range"""
    times = [l[:5] for l in tools.search_by_time("00:00", "01:00").splitlines()]
    assert times[:3] == ["00:01", "00:06", "00:11"]
    assert all("00:00" <= t < "01:00" for t in times)
    assert times == sorted(times)


@needs_db
def test_tool_get_alerts_high_only():
    """get_alerts('HIGH') returns only HIGH lines"""
    lines = tools.get_alerts("HIGH").splitlines()
    assert lines and all(" HIGH " in l for l in lines)


@needs_db
@pytest.mark.slow
def test_tool_search_by_meaning_returns_rows():
    """search_by_meaning returns at least one 'HH:MM Location: ...' line"""
    out = tools.search_by_meaning("suspicious person at night")
    assert out != "No matching records."
    assert ":" in out.splitlines()[0]


def test_tools_return_no_records_message_for_unknown_input():
    """Unknown object or invalid time gives the standard message, never an exception"""
    assert tools.search_by_object("helicopter") == "No matching records."
    assert tools.search_by_time("99:99", "10:00") == "No matching records."


@needs_db
def test_t18_summarize_day_is_one_sentence():
    """T18: summarize_day returns exactly one sentence with no newline"""
    s = tools.summarize_day()
    assert "\n" not in s
    assert s.endswith(".") and s.count(".") == 1
    
@needs_db
def test_tool_search_by_time_wraps_midnight():
    """search_by_time('21:00','05:00') covers both sides of midnight and nothing else"""
    times = [l[:5] for l in tools.search_by_time("21:00", "05:00").splitlines()]
    assert "21:00" in times and "23:15" in times and "00:01" in times and "04:40" in times
    assert "19:15" not in times and "12:00" not in times and "05:00" not in times


# ---------------------------------------------------------------- agent with fake LLM

@needs_db
def test_t17_vehicle_question_gives_llm_the_vehicle_records():
    """T17: for 'what vehicles came today' the LLM receives truck, van and car/sedan records"""
    fake = FakeChatModel(tool_name="vehicle_report")
    agent = online_agent(fake)
    answer = agent.ask("What vehicles came today?")

    tool_msgs = [m for m in fake.calls[-1] if isinstance(m, ToolMessage)]
    handed = tool_msgs[-1].content.lower()
    assert "ford f150" in handed and "van" in handed and "car" in handed
    # the extractor stores a sedan as 'car', so check the frame descriptions too
    assert "sedan" in tools.search_by_object("car").lower()
    assert "Recommendation:" in answer


@needs_db
def test_agent_passes_tool_arguments_to_the_tool():
    """The agent runs the tool the LLM asked for, with the LLM's arguments"""
    fake = FakeChatModel(tool_name="get_alerts", args={"severity": "HIGH"})
    agent = online_agent(fake)
    agent.ask("Any high alerts?")
    tool_msgs = [m for m in fake.calls[-1] if isinstance(m, ToolMessage)]
    assert all(" HIGH " in l for l in tool_msgs[-1].content.splitlines())


@needs_db
def test_five_follow_up_questions_carry_earlier_turns():
    """Five questions in a row: the LLM context on question 5 contains question 1"""
    fake = FakeChatModel(tool_name="summarize_day")
    agent = online_agent(fake)
    questions = ["first question about trucks", "second question", "third question",
                 "fourth question", "fifth question"]
    for q in questions:
        agent.ask(q)

    first_human_msg_of_last_call = fake.calls[-1][1].content
    assert "first question" in first_human_msg_of_last_call
    assert "fourth question" in first_human_msg_of_last_call
    assert len(agent.ctx._turns) == 5


def test_agent_falls_back_to_offline_when_llm_fails():
    """If the online call raises, ask() answers in offline mode instead of crashing"""

    class BrokenModel:
        def invoke(self, messages):
            raise RuntimeError("rate limit")

    agent = online_agent(BrokenModel())
    answer = agent.ask("What vehicles came today?")
    assert answer.startswith("(offline mode)")
    assert agent.offline is True


# ---------------------------------------------------------------- offline keyword router

@needs_db
@pytest.mark.parametrize("question", [
    "Show me vehicles", "Show alerts", "suspicious activity", "night activity", "gate status",
])
def test_keyword_router_always_ends_with_recommendation(question):
    """Every keyword-router answer ends with a Recommendation line"""
    assert "Recommendation:" in keyword_router(question)


@needs_db
def test_agent_offline_prefix_and_context():
    """Offline answers start with '(offline mode)' and are stored as turns"""
    agent = DroneAgent(offline=True)
    answer = agent.ask("What vehicles were seen?")
    assert answer.startswith("(offline mode)")
    assert len(agent.ctx._turns) == 1


def test_agent_reset_clears_context():
    """ctx.reset() clears turns, alerts and vehicle counts"""
    agent = DroneAgent(offline=True)
    agent.ask("Question 1")
    agent.ctx.reset()
    assert agent.ctx._turns == [] and agent.ctx.alerts == [] and agent.ctx.vehicle_counts == {}


# ---------------------------------------------------------------- context memory

@pytest.fixture
def day_db(tmp_path):
    """A temporary database holding the processed sample day."""
    path = str(tmp_path / "ctx.db")
    db = FrameDB(path)
    engine = AlertEngine()
    for fr in load_frames(str(ROOT / "data" / "sample_data.json")):
        objs = extract_objects(fr.description)
        db.add_frame(fr, objs)
        alert = engine.process(fr, objs)
        if alert:
            db.add_alert(alert)
    db.close()
    return path


def test_context_memory_vehicle_counts_and_alerts(day_db):
    """Context names the F150 separately (12:00, 17:30) and lists HIGH alerts first"""
    ctx = ContextMemory(db_path=day_db)
    ctx.build_from_db()
    assert ctx.vehicle_times["Blue Ford F150 (truck)"] == ["12:00", "17:30"]
    assert ctx.vehicle_counts["Blue Ford F150 (truck)"] == 2
    assert ctx.object_types["truck"]["last_seen"] >= "17:30"
    text = ctx.as_text()
    assert "00:01 R-A" in text and "23:15 R-D" in text
    assert text.index("HIGH:") < text.index("MEDIUM:") < text.index("LOW:")
    ctx.build_from_db()                      # second call must not duplicate alerts
    assert len(ctx.alerts) == len(set((a["time"], a["rule"]) for a in ctx.alerts))


def test_context_memory_long_chat_stays_small(day_db):
    """After 12 turns: at most 1500 chars, last turn in detail, older turns summarized"""
    ctx = ContextMemory(db_path=day_db)
    ctx.build_from_db()
    for i in range(12):
        ctx.add_turn(f"question {i}", f"answer {i}")
    text = ctx.as_text()
    assert len(text) <= 1500
    assert "question 11" in text
    assert len(ctx._turns) == 6
    assert ctx._older_summary != ""


# ---------------------------------------------------------------- live test (opt-in)

@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_TESTS") != "1",
                    reason="set RUN_LIVE_TESTS=1 and a real GROQ_API_KEY to run")
@needs_db
def test_live_agent_answers_with_groq():
    """LIVE: the real Groq agent mentions the truck when asked about vehicles"""
    agent = DroneAgent()
    if agent.offline:
        pytest.skip("Groq not available (no key or init failed)")
    answer = agent.ask("What vehicles came today?")
    assert not answer.startswith("(offline mode)")
    assert "truck" in answer.lower() or "f150" in answer.lower()
    
    
@needs_db
def test_tool_search_by_time_wraps_midnight():
    """search_by_time('21:00','05:00') covers both sides of midnight and nothing else"""
    times = [l[:5] for l in tools.search_by_time("21:00", "05:00").splitlines()]
    assert "21:00" in times and "23:15" in times and "00:01" in times and "04:40" in times
    assert "19:15" not in times and "12:00" not in times and "05:00" not in times


@needs_db
def test_summary_names_the_high_alerts_in_one_sentence():
    """summarize_day is one sentence and mentions the HIGH alert count and Main Gate"""
    s = tools.summarize_day()
    assert "\n" not in s and s.endswith(".") and s.count(".") == 1
    assert "HIGH" in s and "Main Gate" in s