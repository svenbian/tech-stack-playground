# Producer: adds jobs to the queue.
import sqlite3

db = sqlite3.connect("jobs.db")
db.execute("""CREATE TABLE IF NOT EXISTS jobs (
    id     TEXT PRIMARY KEY,
    task   TEXT,
    status TEXT
)""")

def add(job_id, task):
    db.execute("INSERT OR IGNORE INTO jobs VALUES (?, ?, 'waiting')", (job_id, task))
    db.commit()

add("email-1", "Reply to tenant about leak")
add("email-1", "Reply to tenant about leak")   # same job, added twice

print(db.execute("SELECT * FROM jobs").fetchall())
