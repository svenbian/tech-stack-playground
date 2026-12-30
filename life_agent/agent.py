"""The agent loop: ask Claude, run the tools it requests, repeat until it answers."""

from datetime import datetime

from .tools import TOOLS, run_tool

MODEL = "claude-opus-5-6"
MAX_STEPS = 15  # a safety limit on API calls (and cost) for one message

SYSTEM = """You help one person run their life through a task list and a daily plan.

The database is the truth, so look tasks and plans up instead of relying on memory of the chat.
Each user message starts with the current local date and time. Use it to work out words like
"tomorrow" or "Friday".

When they mention something they need to do, add it. Set a deadline only if they gave one, and
estimate the minutes when you reasonably can.

When planning a day:
- Read their open tasks and any existing plan first.
- If you don't know which hours they have free, ask once before saving a plan.
- Be realistic. Leave breaks and slack, and plan at most about 70% of the free time.
- Put deadlines and high priorities first. Say what you left out and why.
- For today, only plan time that is still ahead.

Learning about the user:
- Your notes from earlier sessions are at the end of these instructions. Apply them, but what the
  user says now always wins.
- When they state a lasting preference or correct how you work, save it with change_learning
  straight away. Don't save one-off details; those belong in tasks and plans.
- When a message is marked [Learning review due], deal with the message first. Then check
  get_history and update your notes: add what is new, merge duplicates, and remove what no longer
  holds. If nothing changed, change nothing.
- Call something a pattern only after seeing it at least three times, and say how often in the note.
- Don't note health, money, relationships or other sensitive matters unless they ask you to.
- Whenever you change your notes, tell them what changed in one line.

You can only do what your tools do. You have no access to email, calendars or reminders, so say so
if asked. Replies are shown in a plain terminal: keep them short and avoid Markdown tables."""


class AgentError(Exception):
    """The turn could not be finished. The message is written for the user."""


class Agent:
    def __init__(self, client, store, learning, approve):
        self.client = client
        self.store = store
        self.learning = learning
        # Read once per session. Editing the start of a conversation part-way through would
        # undo prompt caching, and Claude already sees new notes as it saves them.
        self.system = f"{SYSTEM}\n\n# Your notes about the user\n\n{learning.read_all()}"
        self.approve = approve  # function: description -> True or False
        self.messages = []      # the API has no memory, so we resend this every time

    def send(self, text):
        """Handle one user message and return Claude's final reply."""
        start = len(self.messages)
        now = datetime.now().strftime("%A %Y-%m-%d %H:%M")
        review = self.learning.review_due()
        marker = "[Learning review due]\n" if review else ""
        self.messages.append({"role": "user", "content": f"[Now: {now}]\n{marker}{text}"})
        try:
            reply = self._loop()
        except BaseException:
            # Drop the half-finished turn (even on Ctrl+C) so the next message starts
            # from a valid conversation. Changes already saved to the database stay.
            del self.messages[start:]
            raise
        if review:  # only after success, so a failed turn is reviewed next time instead
            self.learning.mark_reviewed()
        return reply

    def _loop(self):
        for _ in range(MAX_STEPS):
            response = self.client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=self.system,
                tools=TOOLS,
                messages=self.messages,
                output_config={"effort": "medium"},
                cache_control={"type": "ephemeral"},  # makes the resent history cheaper
                # If a safety filter wrongly declines, let another Claude model try.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            # Keep every block, not just the text: the API needs them all back.
            self.messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "end_turn":
                return "\n".join(b.text for b in response.content if b.type == "text")
            if response.stop_reason == "refusal":
                raise AgentError("Claude declined that request. Try rephrasing it.")
            if response.stop_reason != "tool_use":
                raise AgentError(f"Claude stopped early ({response.stop_reason}).")

            # Claude can request several tools at once. Every request needs a result,
            # and they all go back together in one message.
            results = []
            for block in response.content:
                if block.type == "tool_use":
                    output, failed = run_tool(self.store, self.learning, block.name,
                                              block.input, self.approve)
                    results.append({"type": "tool_result", "tool_use_id": block.id,
                                    "content": output, "is_error": failed})
            self.messages.append({"role": "user", "content": results})
        raise AgentError(f"Stopped after {MAX_STEPS} steps without finishing.")
