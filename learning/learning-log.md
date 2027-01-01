# Learning log

## How we learn best
- Small steps with one or two gaps to fill in. Sven got all four gaps right.
- Tie ideas to code already in this repo (the life agent is a small delegate).
- Sven wants to see code running on a laptop, so save crash experiments for then.

## Session 1: queues (1 Jan 2027)
**Most important idea:** the order of "do it" and "save that it's done" decides what a crash can break.

- `PRIMARY KEY` with `INSERT OR IGNORE` stops the same job being *added* twice: two adds gave one row. Without `PRIMARY KEY` they gave two.
- That doesn't stop a job being *done* twice. An ID only helps if it is saved and checked before acting.
- The `status` column is the worker's memory. It is on disk, so it survives a restart: the second worker run printed "Nothing to do".
- Permissions should fail safe. In the life agent, a tool not listed in `RUNS_FREELY` needs a yes.
- Memory for a model is roughly weights + (KV cache x conversations at once).

**Stopped at:** step 3, the crash. Nothing has been run or guessed yet.

### Pick up here
In `learning/job_queue`, use `python3` if `python` isn't found:

1. Run `python queue_demo.py`.
2. In `worker.py`, add `raise SystemExit("CRASH!")` just below the `SENDING EMAIL` line, indented the same.
3. **Write down a guess:** across steps 4 and 5, how many times will "SENDING EMAIL" print, and why?
4. Run `python worker.py`.
5. Delete the crash line and run `python worker.py` again.

To start over, delete `jobs.db`.

## Slips to watch for
- Thinking a unique ID prevents duplicates by itself.
- Putting the watchdog inside the thing it watches.
- Assuming a new tool runs without approval.

(From the quiz. The answers matched the example reply, so they may have been copied. Re-test before relying on these.)

## Quiz next
- A worker crashes after acting but before saving. What does the retry do?
- What if the worker saves "done" first and then crashes before sending?
- Where must a watchdog run, and what does it look for?
- What happens if two workers look for a waiting job at the same moment?
- A new tool is added and nobody updates the permissions. What should happen?

Also due: exercises 1 to 5 from the AI delegates notes on 2 Jan 2027.

## Quiz results
- 1 Jan 2027: 1 out of 4. Right: KV cache per conversation. Missed: default permissions, watchdog placement, crash before saving.

## Skills made
- None yet.
