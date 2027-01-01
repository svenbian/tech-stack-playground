# Worker: takes one waiting job, does it, marks it done. The "email" is only a print.
import sqlite3

db = sqlite3.connect("jobs.db")

job = db.execute("SELECT id, task FROM jobs WHERE status = 'waiting' LIMIT 1").fetchone()
if job is None:
    print("Nothing to do")
else:
    job_id, task = job
    print("SENDING EMAIL:", task)
    db.execute("UPDATE jobs SET status = 'done' WHERE id = ?", (job_id,))
    db.commit()
    print("Saved as done")
