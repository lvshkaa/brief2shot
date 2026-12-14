"""CLI: python run.py briefs/coffee_launch.md"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from agent.agent import AgentError, run_agent

load_dotenv()


def main():
    parser = argparse.ArgumentParser(description="Turn an ad brief into a production package.")
    parser.add_argument("brief", help="path to a .md or .txt file with the brief")
    parser.add_argument("--out", default="output", help="where to save packages (default: output)")
    args = parser.parse_args()

    brief_path = Path(args.brief)
    if not brief_path.exists():
        sys.exit(f"Brief not found: {brief_path}")

    print(f"Brief: {brief_path}\n")
    try:
        result = run_agent(brief_path.read_text(encoding="utf-8"), output_dir=Path(args.out))
    except AgentError as e:
        sys.exit(f"\nAgent failed: {e}")

    print(f"\nDone in {result['steps']} steps, {result['shots']} shots.")
    print(f"Saved to: {result['folder']}")
    if result["summary"]:
        print(f"\n{result['summary']}")


if __name__ == "__main__":
    main()
