"""Tests use a scripted stand-in for Claude, so they are free and need no API key.

They check our code (storage rules, approvals, the loop), not how clever Claude is.
"""

import json
from types import SimpleNamespace as Obj

import pytest

from life_agent.agent import MAX_STEPS, Agent, AgentError
from life_agent.store import Store
from life_agent.tools import RUNS_FREELY, TOOLS, run_tool


@pytest.fixture
def store():
    return Store(":memory:")


def never_ask(description):
    pytest.fail(f"Should not have asked for approval: {description}")


def text(value, stop_reason="end_turn"):
    return Obj(stop_reason=stop_reason, content=[Obj(type="text", text=value)])


def calls(*requests):
    return Obj(stop_reason="tool_use", content=[
        Obj(type="tool_use", id=f"call_{n}", name=name, input=tool_input)
        for n, (name, tool_input) in enumerate(requests)])


class FakeClient:
    """Returns the scripted responses in order and records what it was sent."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.sent = []
        self.beta = Obj(messages=Obj(create=self.create))

    def create(self, **request):
        self.sent.append(list(request["messages"]))
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        return response


# --- storage ---------------------------------------------------------------

def test_tasks_sort_by_deadline_then_priority(store):
    store.add_task("someday")
    store.add_task("later", due_date="2027-02-01")
    store.add_task("soon, low", due_date="2027-01-01", priority="low")
    store.add_task("soon, high", due_date="2027-01-01", priority="high")
    assert [t["title"] for t in store.list_tasks()] == [
        "soon, high", "soon, low", "later", "someday"]


def test_completing_and_reopening_a_task(store):
    task = store.add_task("Call dentist")
    assert store.update_task(task["id"], status="done")["completed_at"]
    assert store.list_tasks() == []
    assert len(store.list_tasks("done")) == len(store.list_tasks("all")) == 1
    assert store.update_task(task["id"], status="open")["completed_at"] is None


def test_update_changes_only_what_was_sent(store):
    task = store.add_task("Pay rent", due_date="2027-01-01", priority="high")
    updated = store.update_task(task["id"], due_date=None)
    assert updated["due_date"] is None
    assert updated["priority"] == "high"


@pytest.mark.parametrize("bad", [
    {"title": "  "}, {"title": "x", "due_date": "tomorrow"}, {"title": "x", "due_date": "2027-02-30"},
    {"title": "x", "priority": "urgent"}, {"title": "x", "estimate_minutes": 0}])
def test_bad_tasks_are_rejected(store, bad):
    with pytest.raises(ValueError):
        store.add_task(**bad)
    assert store.list_tasks() == []


def slot(start, end, title="x", **extra):
    return {"start_time": start, "end_time": end, "title": title, **extra}


@pytest.mark.parametrize("items", [
    [slot("09:00", "10:00"), slot("09:30", "11:00")],
    [slot("10:00", "09:00")], [slot("9:00", "10:00")], [slot("09:00", "10:00", task_id=99)],
    [{"title": "no times"}], ["not an object"]])
def test_impossible_plans_are_rejected_and_keep_the_old_one(store, items):
    store.save_plan("2027-01-01", [slot("08:00", "08:30", "Keep me")])
    with pytest.raises(ValueError):
        store.save_plan("2027-01-01", items)
    assert [i["title"] for i in store.get_plan("2027-01-01")] == ["Keep me"]


def test_plan_is_sorted_and_survives_task_deletion(store):
    task = store.add_task("Write CV")
    store.save_plan("2027-01-01", [slot("10:00", "11:00", "Write CV", task_id=task["id"]),
                                   slot("09:00", "10:00", "Walk")])
    store.delete_task(task["id"])
    assert [(i["title"], i["task_id"]) for i in store.get_plan("2027-01-01")] == [
        ("Walk", None), ("Write CV", None)]


# --- tools and approval ----------------------------------------------------

def test_every_tool_matches_a_store_method():
    names = {tool["name"] for tool in TOOLS}
    assert all(callable(getattr(Store, name)) for name in names)
    assert names - RUNS_FREELY == {"delete_task"}


def test_delete_happens_only_after_a_yes(store):
    task = store.add_task("Old idea")
    asked = []

    def refuse(description):
        asked.append(description)
        return False

    _, failed = run_tool(store, "delete_task", {"task_id": task["id"]}, refuse)
    assert failed and len(store.list_tasks()) == 1
    assert "Old idea" in asked[0]  # shows the real title, not just an id

    _, failed = run_tool(store, "delete_task", {"task_id": task["id"]}, lambda _: True)
    assert not failed and store.list_tasks() == []


@pytest.mark.parametrize("name,tool_input", [
    ("add_task", {}), ("add_task", {"title": "x", "colour": "red"}),
    ("update_task", {"task_id": 99, "status": "done"}), ("delete_task", {"task_id": 99}),
    ("delete_task", {}), ("conn", {}), ("get_task", {"task_id": 1})])
def test_bad_tool_calls_become_messages_not_crashes(store, name, tool_input):
    output, failed = run_tool(store, name, tool_input, never_ask)
    assert failed and output


# --- the loop --------------------------------------------------------------

def test_loop_runs_all_tools_and_returns_results_together(store):
    client = FakeClient(calls(("add_task", {"title": "Buy milk"}), ("add_task", {})), text("Added."))
    assert Agent(client, store, never_ask).send("buy milk") == "Added."
    assert [t["title"] for t in store.list_tasks()] == ["Buy milk"]
    good, bad = client.sent[1][-1]["content"]
    assert (good["tool_use_id"], good["is_error"]) == ("call_0", False)
    assert json.loads(good["content"])["title"] == "Buy milk"
    assert (bad["tool_use_id"], bad["is_error"]) == ("call_1", True)


@pytest.mark.parametrize("failure", [
    text("", "refusal"), text("cut o", "max_tokens"), ConnectionError(), KeyboardInterrupt()])
def test_failed_turn_leaves_the_conversation_usable(store, failure):
    client = FakeClient(text("Hi"), calls(("list_tasks", {})), failure, text("Back"))
    agent = Agent(client, store, never_ask)
    agent.send("hello")
    before = list(agent.messages)
    with pytest.raises((AgentError, ConnectionError, KeyboardInterrupt)):
        agent.send("oops")
    assert agent.messages == before
    assert agent.send("again") == "Back"


def test_truncated_tool_calls_are_not_run(store):
    response = calls(("add_task", {"title": "half a ti"}))
    response.stop_reason = "max_tokens"
    with pytest.raises(AgentError):
        Agent(FakeClient(response), store, never_ask).send("add something")
    assert store.list_tasks() == []


def test_loop_gives_up_eventually(store):
    client = FakeClient(*[calls(("list_tasks", {})) for _ in range(MAX_STEPS + 1)])
    with pytest.raises(AgentError):
        Agent(client, store, never_ask).send("loop forever")
    assert len(client.sent) == MAX_STEPS
