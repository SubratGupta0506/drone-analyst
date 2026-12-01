#!/usr/bin/env python3
"""
Command-line chat interface for DroneAgent.
Usage:
    python src/chat.py          # Online mode (Groq LLM with tool-calling)
    python src/chat.py --offline # Offline mode (keyword router fallback)
"""

import argparse
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agent import DroneAgent


def main():
    parser = argparse.ArgumentParser(description="Drone Security Analyst Chat")
    parser.add_argument("--offline", action="store_true", help="Use offline fallback mode")
    args = parser.parse_args()

    print("=" * 50)
    print("Drone Security Analyst Chat")
    print("=" * 50)
    print("Note: Frame descriptions are simulated data.")
    print("Type 'quit' or 'exit' to end the session.")
    print("Special commands: 'summary' | 'alerts'")
    mode = "Online (Groq LLM)" if not args.offline else "Offline (keyword router)"
    print(f"Mode: {mode}")
    print("-" * 50)

    agent = DroneAgent(offline=args.offline)

    try:
        while True:
            try:
                user_input = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break

            # Handle empty input
            if not user_input:
                continue

            # Handle exit commands
            if user_input.lower() in ("quit", "exit"):
                print("\nGoodbye!")
                break

            # Handle special commands
            if user_input.lower() == "summary":
                from tools import summarize_day
                result = summarize_day()
                print(result)
                if "Recommendation:" not in result:
                    print("Recommendation: Review daily activity periodically.")
                agent.ctx.add_turn(user_input, result)
                continue

            if user_input.lower() == "alerts":
                from tools import get_alerts
                result = get_alerts()
                print(result)
                if "Recommendation:" not in result:
                    print("Recommendation: Check alerts regularly for security incidents.")
                agent.ctx.add_turn(user_input, result)
                continue

            # Use the agent for regular questions
            try:
                answer = agent.ask(user_input)
                print(f"\n{answer}")
            except Exception as e:
                print(f"Error processing question: {e}")

    except KeyboardInterrupt:
        pass
    finally:
        print("\nSession ended.")


if __name__ == "__main__":
    main()