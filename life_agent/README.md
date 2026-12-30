# Life agent

A terminal assistant that keeps your task list and plans your day. You talk to it normally; it
stores everything in a SQLite file on your computer (`life_agent.db`, ignored by git).

What you type, plus any tasks and plans it looks up, is sent to the Claude API. API use is billed.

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

`/tasks` and `/today` read the database directly, so they are instant, free and work without a key.
Set `LIFE_AGENT_DB` to keep the data somewhere else.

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
