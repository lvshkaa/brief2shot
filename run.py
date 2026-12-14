"""CLI: python run.py briefs/coffee_launch.md"""

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

# load .env BEFORE importing the agent, so all settings are already in os.environ
load_dotenv(Path(__file__).resolve().parent / ".env")

from agent.agent import AgentError, run_agent  # noqa: E402


def main():
    # Windows console may use cp1251 and crash on characters like "é" - force UTF-8
    sys.stdout.reconfigure(encoding="utf-8")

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
    except Exception as e:
        # API errors (wrong key, no balance, network): show a short message instead of a traceback
        sys.exit(f"\nAPI error: {type(e).__name__}: {e}")

    print(f"\nDone in {result['steps']} steps, {result['shots']} shots.")
    print(f"Saved to: {result['folder']}")
    if result["summary"]:
        print(f"\n{result['summary']}")


if __name__ == "__main__":
    main()
