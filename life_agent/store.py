"""Storage: every SQL statement lives here. Nothing in this file knows about AI."""

import sqlite3
from datetime import date, datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    due_date TEXT,                          -- YYYY-MM-DD, or NULL for no deadline
    priority TEXT NOT NULL DEFAULT 'medium',
    estimate_minutes INTEGER,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    completed_at TEXT
);
CREATE TABLE IF NOT EXISTS plan_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_date TEXT NOT NULL,
    start_time TEXT NOT NULL,               -- HH:MM, 24-hour
    end_time TEXT NOT NULL,
    title TEXT NOT NULL,
    task_id INTEGER REFERENCES tasks(id) ON DELETE SET NULL
);
"""

PRIORITIES = ("high", "medium", "low")
STATUSES = ("open", "done")
EDITABLE = ("title", "notes", "due_date", "priority", "estimate_minutes", "status")


def _check_date(value):
    # strptime alone would accept "2026-1-5", which sorts wrongly as text.
    try:
        valid = date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise ValueError(f"Dates must be real and look like YYYY-MM-DD, got {value!r}")


def _check_time(value):
    try:
        valid = datetime.strptime(value, "%H:%M").strftime("%H:%M") == value
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise ValueError(f"Times must look like HH:MM (24-hour), got {value!r}")


def _check_task_fields(fields):
    if "title" in fields and not (isinstance(fields["title"], str) and fields["title"].strip()):
        raise ValueError("A task needs a title")
    if "notes" in fields and not isinstance(fields["notes"], str):
        raise ValueError("notes must be text")
    if fields.get("due_date") is not None:
        _check_date(fields["due_date"])
    if "priority" in fields and fields["priority"] not in PRIORITIES:
        raise ValueError(f"priority must be one of {PRIORITIES}")
    if "status" in fields and fields["status"] not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    minutes = fields.get("estimate_minutes")
    if minutes is not None and (type(minutes) is not int or minutes <= 0):
        raise ValueError("estimate_minutes must be a whole number above 0")


class Store:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")  # SQLite leaves this off by default
        self.conn.executescript(SCHEMA)

    def add_task(self, title, notes="", due_date=None, priority="medium", estimate_minutes=None):
        _check_task_fields({"title": title, "notes": notes, "due_date": due_date,
                            "priority": priority, "estimate_minutes": estimate_minutes})
        with self.conn:  # commits on success, rolls back on error
            cursor = self.conn.execute(
                "INSERT INTO tasks (title, notes, due_date, priority, estimate_minutes, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (title.strip(), notes, due_date, priority, estimate_minutes, _now()),
            )
        return self.get_task(cursor.lastrowid)

    def get_task(self, task_id):
        row = self.conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            raise ValueError(f"There is no task with id {task_id}")
        return dict(row)

    def list_tasks(self, status="open"):
        if status not in (*STATUSES, "all"):
            raise ValueError("status must be open, done or all")
        rows = self.conn.execute(
            """SELECT * FROM tasks WHERE ? IN (status, 'all')
               ORDER BY due_date IS NULL, due_date,
                        CASE priority WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END, id""",
            (status,),
        )
        return [dict(row) for row in rows]

    def update_task(self, task_id, **changes):
        unknown = set(changes) - set(EDITABLE)
        if unknown:
            raise ValueError(f"Cannot change: {sorted(unknown)}")
        if not changes:
            raise ValueError("No changes were given")
        _check_task_fields(changes)
        current = self.get_task(task_id)
        if changes.get("status", current["status"]) != current["status"]:
            changes["completed_at"] = _now() if changes["status"] == "done" else None
        # Column names can't be ? parameters. This is safe because they were
        # checked against EDITABLE above; the values still go through ?.
        columns = ", ".join(f"{name} = ?" for name in changes)
        with self.conn:
            self.conn.execute(f"UPDATE tasks SET {columns} WHERE id = ?",
                              (*changes.values(), task_id))
        return self.get_task(task_id)

    def delete_task(self, task_id):
        task = self.get_task(task_id)
        with self.conn:
            self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        return {"deleted": task}

    def save_plan(self, plan_date, items):
        """Replace the whole plan for one day. Rejects plans that can't happen."""
        _check_date(plan_date)
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise ValueError("items must be a list of objects")
        for item in items:
            _check_time(item.get("start_time"))
            _check_time(item.get("end_time"))
            if item["end_time"] <= item["start_time"]:
                raise ValueError(f"{item.get('title')!r} must end after it starts")
            if not (isinstance(item.get("title"), str) and item["title"].strip()):
                raise ValueError("Every plan item needs a title")
            if item.get("task_id") is not None:
                self.get_task(item["task_id"])
        items = sorted(items, key=lambda item: item["start_time"])
        for earlier, later in zip(items, items[1:]):
            if later["start_time"] < earlier["end_time"]:
                raise ValueError(f"{earlier['title']!r} overlaps {later['title']!r}")
        with self.conn:
            self.conn.execute("DELETE FROM plan_items WHERE plan_date = ?", (plan_date,))
            self.conn.executemany(
                "INSERT INTO plan_items (plan_date, start_time, end_time, title, task_id)"
                " VALUES (?, ?, ?, ?, ?)",
                [(plan_date, i["start_time"], i["end_time"], i["title"], i.get("task_id"))
                 for i in items],
            )
        return self.get_plan(plan_date)

    def get_plan(self, plan_date):
        _check_date(plan_date)
        rows = self.conn.execute(
            """SELECT p.start_time, p.end_time, p.title, p.task_id, t.status AS task_status
               FROM plan_items p LEFT JOIN tasks t ON t.id = p.task_id
               WHERE p.plan_date = ? ORDER BY p.start_time""",
            (plan_date,),
        )
        return [dict(row) for row in rows]

    def get_history(self, days=14):
        """What was planned on each past day, and whether it got done. Excludes today."""
        if type(days) is not int or not 1 <= days <= 90:
            raise ValueError("days must be a whole number from 1 to 90")
        today = date.today()
        rows = self.conn.execute(
            """SELECT p.plan_date, p.start_time, p.end_time, p.title,
                      t.priority, t.estimate_minutes,
                      CASE WHEN t.id IS NULL THEN 'not tracked'
                           WHEN t.status = 'open' THEN 'still open'
                           WHEN date(t.completed_at) <= p.plan_date THEN 'done on time'
                           ELSE 'done later' END AS outcome
               FROM plan_items p LEFT JOIN tasks t ON t.id = p.task_id
               WHERE p.plan_date >= ? AND p.plan_date < ?
               ORDER BY p.plan_date, p.start_time""",
            ((today - timedelta(days=days)).isoformat(), today.isoformat()),
        )
        return [dict(row) for row in rows]


def _now():
    return datetime.now().isoformat(timespec="seconds")
