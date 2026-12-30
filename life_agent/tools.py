"""Tools: the menu of actions Claude may ask for.

Claude never runs anything itself. It reads these descriptions, replies "please
call add_task with this input", and run_tool() decides whether that happens.
"""

import json
import sqlite3

from .learning import TOPICS
from .store import PRIORITIES, STATUSES

DATE = {"type": "string", "description": "YYYY-MM-DD"}
OPTIONAL_DATE = {"type": ["string", "null"], "description": "YYYY-MM-DD, or null for no deadline"}
TASK_ID = {"type": "integer", "description": "The task's id, from list_tasks"}
TASK_FIELDS = {
    "title": {"type": "string", "description": "Short, starting with a verb"},
    "notes": {"type": "string"},
    "due_date": OPTIONAL_DATE,
    "priority": {"type": "string", "enum": list(PRIORITIES)},
    "estimate_minutes": {"type": ["integer", "null"]},
}


def _tool(name, description, properties, required=()):
    return {
        "name": name,
        "description": description,
        "input_schema": {"type": "object", "properties": properties,
                         "required": list(required), "additionalProperties": False},
    }


TOOLS = [
    _tool("add_task", "Add one task to the user's list.", TASK_FIELDS, ["title"]),
    _tool("list_tasks", "List tasks, soonest deadline first. Defaults to open tasks.",
          {"status": {"type": "string", "enum": [*STATUSES, "all"]}}),
    _tool("update_task",
          "Change a task, including marking it done or reopening it. Send only the fields to change.",
          {"task_id": TASK_ID, **TASK_FIELDS,
           "status": {"type": "string", "enum": list(STATUSES)}}, ["task_id"]),
    _tool("delete_task",
          "Permanently delete a task. For finished tasks use update_task with status done instead. "
          "The program asks the user to confirm, so don't ask them yourself first.",
          {"task_id": TASK_ID}, ["task_id"]),
    _tool("get_plan", "Read the saved plan for one day. An empty list means no plan yet.",
          {"plan_date": DATE}, ["plan_date"]),
    _tool("save_plan",
          "Save the plan for one day. This replaces that day's whole plan, so include every item "
          "to keep. Items must not overlap.",
          {"plan_date": DATE,
           "items": {"type": "array", "items": {
               "type": "object",
               "properties": {
                   "start_time": {"type": "string", "description": "HH:MM, 24-hour"},
                   "end_time": {"type": "string", "description": "HH:MM, 24-hour"},
                   "title": {"type": "string"},
                   "task_id": {"type": ["integer", "null"],
                               "description": "The matching task, if there is one"}},
               "required": ["start_time", "end_time", "title"],
               "additionalProperties": False}}},
          ["plan_date", "items"]),
    _tool("get_history",
          "See what was planned on past days and whether it got done. Defaults to 14 days. "
          "'not tracked' means the item had no task, so its outcome is unknown.",
          {"days": {"type": "integer", "description": "1 to 90"}}),
    _tool("change_learning",
          "Update your notes about the user, which you see at the start of every session. To correct "
          "a note, remove the old wording and add the new one in the same call. Topics: "
          + "; ".join(f"{name} = {meaning}" for name, meaning in TOPICS.items()),
          {"topic": {"type": "string", "enum": list(TOPICS)},
           "add": {"type": "array", "items": {"type": "string"},
                   "description": "New notes, one short fact each"},
           "remove": {"type": "array", "items": {"type": "string"},
                      "description": "Existing notes to remove, worded exactly as they are"}},
          ["topic"]),
]

# Tools that run without asking. Anything not listed here needs a yes, so a new
# tool (send_email, say) is safe by default even if you forget to think about it.
RUNS_FREELY = {"add_task", "list_tasks", "update_task", "get_plan", "save_plan",
               "get_history", "change_learning"}


def run_tool(store, learning, name, tool_input, approve):
    """Run one tool call. Returns (text for Claude, whether it failed).

    Problems are returned rather than raised, so Claude can read them and fix its request.
    """
    if name not in {tool["name"] for tool in TOOLS}:
        return f"Unknown tool: {name}", True
    try:
        if name not in RUNS_FREELY and not approve(_describe(store, name, tool_input)):
            return "The user said no. Nothing was changed. Don't retry unless they ask.", True
        owner = learning if name == "change_learning" else store
        result = getattr(owner, name)(**tool_input)
    except (TypeError, ValueError, OSError, sqlite3.Error) as error:
        return f"Error: {error}", True
    return json.dumps(result), False


def _describe(store, name, tool_input):
    """Say what is about to happen, using facts from the database, not Claude's wording."""
    if name == "delete_task":
        task = store.get_task(tool_input.get("task_id"))
        return f"Permanently delete task {task['id']}: {task['title']}"
    return f"{name}: {json.dumps(tool_input)}"
