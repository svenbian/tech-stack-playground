"""Tests use a scripted stand-in for Claude, so they are free and need no API key.

They check our code (storage rules, approvals, the loop), not how clever Claude is.
"""

import json
from datetime import date, timedelta
from types import SimpleNamespace as Obj

import pytest

from life_agent.agent import MAX_STEPS, Agent, AgentError
from life_agent.learning import MAX_NOTES, Learning
from life_agent.store import Store
from life_agent.tools import RUNS_FREELY, TOOLS, run_tool


@pytest.fixture
def store():
    return Store(":memory:")


@pytest.fixture
def learning(tmp_path):
    return Learning(tmp_path / "learning")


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

def test_every_tool_matches_a_real_method():
    names = {tool["name"] for tool in TOOLS}
    assert all(callable(getattr(Store, name, None) or getattr(Learning, name, None)) for name in names)
    assert names - RUNS_FREELY == {"delete_task"}


def test_delete_happens_only_after_a_yes(store, learning):
    task = store.add_task("Old idea")
    asked = []

    def refuse(description):
        asked.append(description)
        return False

    _, failed = run_tool(store, learning, "delete_task", {"task_id": task["id"]}, refuse)
    assert failed and len(store.list_tasks()) == 1
    assert "Old idea" in asked[0]  # shows the real title, not just an id

    _, failed = run_tool(store, learning, "delete_task", {"task_id": task["id"]}, lambda _: True)
    assert not failed and store.list_tasks() == []


@pytest.mark.parametrize("name,tool_input", [
    ("add_task", {}), ("add_task", {"title": "x", "colour": "red"}),
    ("update_task", {"task_id": 99, "status": "done"}), ("delete_task", {"task_id": 99}),
    ("delete_task", {}), ("conn", {}), ("get_task", {"task_id": 1})])
def test_bad_tool_calls_become_messages_not_crashes(store, learning, name, tool_input):
    output, failed = run_tool(store, learning, name, tool_input, never_ask)
    assert failed and output


# --- the loop --------------------------------------------------------------

def test_loop_runs_all_tools_and_returns_results_together(store, learning):
    client = FakeClient(calls(("add_task", {"title": "Buy milk"}), ("add_task", {})), text("Added."))
    assert Agent(client, store, learning, never_ask).send("buy milk") == "Added."
    assert [t["title"] for t in store.list_tasks()] == ["Buy milk"]
    good, bad = client.sent[1][-1]["content"]
    assert (good["tool_use_id"], good["is_error"]) == ("call_0", False)
    assert json.loads(good["content"])["title"] == "Buy milk"
    assert (bad["tool_use_id"], bad["is_error"]) == ("call_1", True)


@pytest.mark.parametrize("failure", [
    text("", "refusal"), text("cut o", "max_tokens"), ConnectionError(), KeyboardInterrupt()])
def test_failed_turn_leaves_the_conversation_usable(store, learning, failure):
    client = FakeClient(text("Hi"), calls(("list_tasks", {})), failure, text("Back"))
    agent = Agent(client, store, learning, never_ask)
    agent.send("hello")
    before = list(agent.messages)
    with pytest.raises((AgentError, ConnectionError, KeyboardInterrupt)):
        agent.send("oops")
    assert agent.messages == before
    assert agent.send("again") == "Back"


def test_truncated_tool_calls_are_not_run(store, learning):
    response = calls(("add_task", {"title": "half a ti"}))
    response.stop_reason = "max_tokens"
    with pytest.raises(AgentError):
        Agent(FakeClient(response), store, learning, never_ask).send("add something")
    assert store.list_tasks() == []


def test_loop_gives_up_eventually(store, learning):
    client = FakeClient(*[calls(("list_tasks", {})) for _ in range(MAX_STEPS + 1)])
    with pytest.raises(AgentError):
        Agent(client, store, learning, never_ask).send("loop forever")
    assert len(client.sent) == MAX_STEPS


# --- learning --------------------------------------------------------------

def test_notes_can_be_added_corrected_and_survive_restart(learning):
    learning.change_learning("preferences", add=["Works 9 to 5", "Café on Fridays"])
    learning.change_learning("preferences", add=["Works 10 to 6"], remove=["Works 9 to 5"])
    text = Learning(learning.folder).read_all()
    assert "Works 10 to 6" in text and "Café on Fridays" in text
    assert "Works 9 to 5" not in text


def test_notes_can_be_removed_as_displayed_and_are_not_duplicated(learning):
    learning.change_learning("lessons", add=["Plan less", "Plan less"])
    [line] = learning.change_learning("lessons", add=["Plan less"])["notes"]
    assert learning.change_learning("lessons", remove=[line])["notes"] == []


def test_hand_edits_are_kept(learning):
    learning.change_learning("patterns", add=["First"])
    path = learning.folder / "patterns.md"
    path.write_text(path.read_text(encoding="utf-8") + "My own comment\n- My note\n", encoding="utf-8")
    learning.change_learning("patterns", add=["Second"], remove=["My note"])
    text = path.read_text(encoding="utf-8")
    assert "My own comment" in text and "First" in text and "Second" in text
    assert "My note" not in text


@pytest.mark.parametrize("bad", [
    {"topic": "../secrets", "add": ["x"]}, {"topic": "lessons"},
    {"topic": "lessons", "add": ["new"], "remove": ["never saved"]},
    {"topic": "lessons", "add": "not a list"}, {"topic": "lessons", "add": [" "]},
    {"topic": "lessons", "add": ["x" * 301]},
    {"topic": "lessons", "add": [f"note {n}" for n in range(MAX_NOTES + 1)]}])
def test_bad_note_changes_do_nothing(store, learning, bad):
    before = learning.read_all()
    _, failed = run_tool(store, learning, "change_learning", bad, never_ask)
    assert failed and learning.read_all() == before


def test_history_reports_outcomes(store):
    day = (date.today() - timedelta(days=2)).isoformat()
    ids = [store.add_task(title)["id"] for title in ("on time", "late", "open")]
    for task_id in ids[:2]:
        store.update_task(task_id, status="done")
    store.conn.execute("UPDATE tasks SET completed_at = ? WHERE id = ?", (f"{day}T12:00:00", ids[0]))
    store.save_plan(day, [slot(f"{9 + n:02}:00", f"{10 + n:02}:00", task_id=task_id)
                          for n, task_id in enumerate([*ids, None])])
    store.save_plan(date.today().isoformat(), [slot("09:00", "10:00")])
    assert [row["outcome"] for row in store.get_history()] == [
        "done on time", "done later", "still open", "not tracked"]


def test_saved_notes_reach_claude_in_the_next_session(store, learning):
    learning.change_learning("preferences", add=["Hates mornings"])
    assert "Hates mornings" in Agent(FakeClient(), store, learning, never_ask).system


def test_review_happens_once_a_day_and_is_retried_after_failure(store, learning):
    client = FakeClient(text("first ever"), ConnectionError(), text("reviewed"), text("normal"))
    agent = Agent(client, store, learning, never_ask)
    agent.send("a")
    (learning.folder / "last_review.txt").write_text("2020-01-01", encoding="utf-8")
    with pytest.raises(ConnectionError):
        agent.send("b")
    agent.send("c")
    agent.send("d")
    marked = ["[Learning review due]" in sent[-1]["content"] for sent in client.sent]
    assert marked == [False, True, True, False]
