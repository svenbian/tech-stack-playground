# Life agent

A terminal assistant that keeps your task list and plans your day. You talk to it normally; it
stores everything in a SQLite file on your computer (`life_agent.db`, ignored by git).

What you type, its notes about you, and any tasks and plans it looks up are sent to the Claude API. API use is billed.

## Set it up

Needs Python 3.10 or newer. Run these from the repository's top folder:

```
python -m venv .venv
.venv\Scripts\activate            # Windows
source .venv/bin/activate         # macOS / Linux
pip install -r life_agent/requirements.txt
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

To set a key for the current terminal instead: `$env:ANTHROPIC_API_KEY="..."` in PowerShell, or
`export ANTHROPIC_API_KEY="..."` on macOS / Linux. Never commit a key.

## Use it

```
python -m life_agent                  # chat
python -m life_agent "plan my day"    # one question, then exit
```

Try: *"I need to renew my passport by 20 January and call the dentist"*, then
*"Plan tomorrow, I'm free 9 to 1"*.

`/tasks`, `/today` and `/learning` read your files directly, so they are instant, free and work without a key.
Set `LIFE_AGENT_DB` to keep the data somewhere else; the learning folder sits next to it.

## How it learns

It keeps short, dated notes about you in `life_agent_learning/` (ignored by git):

| File | Holds |
|---|---|
| `preferences.md` | What you've told it: working hours, routines, planning style |
| `patterns.md` | What your history shows, such as which kinds of task get postponed |
| `lessons.md` | How it should work differently |

- **Straight away:** when you state a preference or correct it, it saves a note.
- **Daily review:** on your first message of each day you use it, it compares recent plans with what
  got done, then updates its notes. This adds a little cost to that message.
- **Every session:** it starts by reading the notes.

The model itself doesn't change. It "learns" because better notes go into each conversation. If a
note is wrong, tell it, or edit the file yourself and restart.

The review relies on tasks being marked done, so tell it when you finish something.

## How it works

```
you -> agent.py -> Claude: "call add_task with {title: ...}"
          ^                      |
          |                      v
          +--- result --- tools.py (allowed? ask you?) -> store.py -> SQLite
       (repeats until Claude replies with text instead of a tool call)
```

| Read in this order | What it teaches |
|---|---|
| `store.py` | SQL, and rules that hold whoever is calling (no overlapping plans, for example) |
| `tools.py` | How a model is told what it can do, and how approval works |
| `agent.py` | The agent loop, the core of any agent |
| `learning.py` | How an agent remembers things between sessions |
| `__main__.py` | The terminal interface and error messages |

Three ideas worth noticing:

1. **Claude only asks; your code acts.** A tool call is a request, which `run_tool` can refuse.
2. **Approval lives in code, not in the prompt.** A model might ignore an instruction, but it can't
   skip an `if`. Tools not listed in `RUNS_FREELY` always ask you first.
3. **Errors go back to Claude.** It reads "Dates must look like YYYY-MM-DD" and corrects itself.

## Tests

```
python -m pytest life_agent
```

They use a scripted stand-in for Claude, so they are free and need no key.

## On an iPad or phone

`life_agent_web/index.html` is the same agent as a private page inside the Claude app. It uses your
Claude account instead of an API key, and saves to that page's own storage, so the two versions
don't share tasks. It only works when published as a Claude artifact, not opened as a file.
