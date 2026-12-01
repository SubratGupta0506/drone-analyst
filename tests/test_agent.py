"""Tests for the DroneAgent class."""
import pytest

from models import Frame
from agent import DroneAgent, keyword_router


def test_t17_agent_offline_mode():
    """T17: DroneAgent works in offline mode without API keys"""
    agent = DroneAgent(offline=True)

    assert agent is not None
    assert agent.offline is True

    # Test that it can answer a simple query using keyword router
    answer = agent.ask("What vehicles were seen?")

    assert answer is not None
    assert len(answer) > 0
    # Should have recommendation line
    assert "Recommendation:" in answer


def test_t18_agent_keyword_router():
    """T18: keyword_router handles basic queries"""
    # Test vehicle_report trigger
    result = keyword_router("What vehicles were seen today?")
    assert result is not None
    assert "Recommendation:" in result

    # Test summarize_day trigger
    result = keyword_router("Summarize the day")
    assert result is not None


@pytest.mark.live
def test_live_agent_ask():
    """LIVE test: DroneAgent.ask returns valid response for real query"""
    # This test is marked live - it may hit external services or require DB setup
    agent = DroneAgent(offline=True)  # Start with offline mode

    # Ask a question that triggers keyword_router
    response = agent.ask("Any HIGH alerts?")

    assert response is not None
    assert len(response) > 0
    # Check it's not just an error message
    assert "Could not initialize" not in response


def test_agent_context_retention():
    """Agent retains conversation context across turns"""
    agent = DroneAgent(offline=True)

    # First question
    agent.ask("What vehicles were seen?")

    # Second question should have context
    agent.ask("How many truck sightings?")

    # Context should have been stored
    assert len(agent.ctx._turns) >= 2, "Context should retain conversation turns"


def test_agent_reset_clears_context():
    """Agent reset clears all stored context"""
    agent = DroneAgent(offline=True)

    # Add some context
    agent.ask("Question 1")
    agent.ask("Question 2")

    # Reset
    agent.ctx.reset()

    # All context should be cleared
    assert len(agent.ctx._turns) == 0
    assert agent.ctx.alerts == []
    assert agent.ctx.vehicle_counts == {}


def test_keyword_router_vehicles():
    """keyword_router 'vehicles' query calls vehicle_report"""
    result = keyword_router("Show me vehicles")
    assert result is not None
    assert "Recommendation:" in result


def test_keyword_router_alerts():
    """keyword_router 'alert' query calls get_alerts"""
    result = keyword_router("Show alerts")
    assert result is not None
    assert "Recommendation:" in result


def test_keyword_router_suspicious():
    """keyword_router 'suspicious' query includes HIGH alerts and semantic search"""
    result = keyword_router("suspicious activity")
    assert result is not None
    assert "Recommendation:" in result


def test_keyword_router_night():
    """keyword_router 'night' query calls night_mode"""
    result = keyword_router("night activity")
    assert result is not None
    assert "Recommendation:" in result


def test_keyword_router_gate():
    """keyword_router 'gate' query includes alerts and semantic search for gate"""
    result = keyword_router("gate status")
    assert result is not None
    assert "Recommendation:" in result