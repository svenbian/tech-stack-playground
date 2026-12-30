"""Learning: what the agent has worked out about you, kept as plain Markdown files.

You can open, edit or delete these files yourself. They are loaded when a session starts.
"""

import re
from datetime import date
from pathlib import Path

TOPICS = {
    "preferences": "What the user has said they want: working hours, routines, planning style",
    "patterns": "What history shows: which plans get finished, what gets postponed",
    "lessons": "How the agent should act differently, learned from corrections and results",
}
MAX_NOTES = 25    # per topic. A limit forces merging, which keeps notes useful and cheap to send
MAX_LENGTH = 300  # characters per note
DATE_SUFFIX = re.compile(r"\s*\(noted \d{4}-\d{2}-\d{2}\)$")


def _clean(note):
    if not isinstance(note, str) or not note.strip():
        raise ValueError("Each note must be non-empty text")
    return DATE_SUFFIX.sub("", " ".join(note.split()).removeprefix("- "))


def _is_note(line):
    return line.startswith("- ") and line[2:].strip() != ""


class Learning:
    def __init__(self, folder):
        self.folder = Path(folder)

    def _lines(self, topic):
        path = self.folder / f"{topic}.md"
        if path.exists():
            return path.read_text(encoding="utf-8").splitlines()
        return [f"# {topic.capitalize()}", f"{TOPICS[topic]}.", ""]

    def _write(self, name, content):
        # Write a copy and swap it in, so a crash can't leave a half-written file.
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.folder / f"{name}.tmp"
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(self.folder / name)

    def change_learning(self, topic, add=(), remove=()):
        """Add and remove notes in one topic. Either every change is made or none is."""
        if topic not in TOPICS:
            raise ValueError(f"topic must be one of {list(TOPICS)}")
        if not isinstance(add, (list, tuple)) or not isinstance(remove, (list, tuple)):
            raise ValueError("add and remove must be lists")
        if not add and not remove:
            raise ValueError("No changes were given")
        lines = self._lines(topic)
        for note in map(_clean, remove):
            kept = [line for line in lines if not (_is_note(line) and _clean(line) == note)]
            if len(kept) == len(lines):
                raise ValueError(f"No note in {topic} says exactly: {note!r}")
            lines = kept
        for note in map(_clean, add):
            if len(note) > MAX_LENGTH:
                raise ValueError(f"Keep each note under {MAX_LENGTH} characters")
            if note not in [_clean(line) for line in lines if _is_note(line)]:
                lines.append(f"- {note} (noted {date.today().isoformat()})")
        notes = [line for line in lines if _is_note(line)]
        if add and len(notes) > MAX_NOTES:
            raise ValueError(f"{topic} is limited to {MAX_NOTES} notes. Merge or remove some first.")
        self._write(f"{topic}.md", "\n".join(lines) + "\n")
        return {"topic": topic, "notes": notes}

    def read_all(self):
        return "\n\n".join("\n".join(self._lines(topic)).strip() for topic in TOPICS)

    # --- the daily review: due on the first message of each new day of use ---

    def review_due(self):
        path = self.folder / "last_review.txt"
        if not path.exists():
            self.mark_reviewed()  # first ever use: there is no history to learn from yet
            return False
        return path.read_text(encoding="utf-8").strip() != date.today().isoformat()

    def mark_reviewed(self):
        self._write("last_review.txt", date.today().isoformat() + "\n")
