"""Terminal interface. Run with: python -m life_agent"""

import os
import sys
from datetime import date
from pathlib import Path

import anthropic

from .agent import Agent, AgentError
from .learning import Learning
from .store import Store

DEFAULT_DB = Path(__file__).resolve().parent.parent / "life_agent.db"
HELP = ("/tasks = open tasks, /today = today's plan, /learning = what I've learned about you, "
        "/quit = leave. Anything else goes to Claude.")


def ask_approval(description):
    try:
        answer = input(f"\n  APPROVE? {description}\n  Type y to allow, anything else to refuse: ")
    except EOFError:  # nobody is there to answer, so the answer is no
        return False
    return answer.strip().lower() in ("y", "yes")


def format_tasks(tasks):
    lines = []
    for task in tasks:
        due = f", due {task['due_date']}" if task["due_date"] else ""
        lines.append(f"{task['id']:>3}  {task['title']} ({task['priority']}{due})")
    return "\n".join(lines) or "No open tasks."


def format_plan(items):
    return "\n".join(
        f"{item['start_time']}-{item['end_time']}  {item['title']}"
        f"{' [done]' if item['task_status'] == 'done' else ''}"
        for item in items
    ) or "No plan for today yet."


def respond(agent, store, text):
    # These read your files directly: instant, free, and no API key needed.
    if text == "/tasks":
        return format_tasks(store.list_tasks())
    if text == "/today":
        return format_plan(store.get_plan(date.today().isoformat()))
    if text == "/learning":
        return agent.learning.read_all()
    if text.startswith("/"):
        return HELP
    client = agent.client
    if not (client.api_key or client.auth_token or client.credentials):
        return "No Claude credentials found. See 'Set it up' in life_agent/README.md."
    try:
        return agent.send(text)
    except AgentError as error:
        problem = str(error)
    except anthropic.AuthenticationError:
        problem = "Your API key was rejected. Check ANTHROPIC_API_KEY."
    except anthropic.RateLimitError:
        problem = "Too many requests, or your usage limit is reached. Wait and try again."
    except anthropic.APIStatusError as error:
        problem = f"Claude API error {error.status_code}: {error.message}"
    except anthropic.APIConnectionError:
        problem = "Could not reach the Claude API. Check your internet connection."
    return f"{problem}\nAny task changes made before this were kept; check with /tasks."


def main():
    db_path = Path(os.environ.get("LIFE_AGENT_DB", DEFAULT_DB))
    store = Store(db_path)
    learning = Learning(db_path.parent / "life_agent_learning")
    agent = Agent(anthropic.Anthropic(), store, learning, ask_approval)
    if len(sys.argv) > 1:
        print(respond(agent, store, " ".join(sys.argv[1:])))
        return
    print(f"Life agent. {HELP}")
    while True:
        try:
            text = input("\nyou> ").strip()
            if text in ("/quit", "/exit"):
                return
            if text:
                print(f"\n{respond(agent, store, text)}")
        except (EOFError, KeyboardInterrupt):
            print()
            return


if __name__ == "__main__":
    main()
