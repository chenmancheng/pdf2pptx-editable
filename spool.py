"""Single-process pilot spool. A transaction replaces the source with its result."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from time import time

TTL = 600


@contextmanager
def database():
    root = Path(os.getenv("PILOT_STATE") or Path.home() / ".pdfpilot")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(root / "jobs.sqlite", timeout=15)
    try:
        with db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS tasks(
                token TEXT PRIMARY KEY, created REAL, editing INTEGER,
                payload BLOB, metadata TEXT, expires REAL, attempts INTEGER DEFAULT 0)""")
            yield db
    finally:
        db.close()


def enqueue(key, data, editing):
    with database() as db:
        db.execute("INSERT INTO tasks VALUES (?,?,?,?,NULL,?,0)",
                   (key,time(),int(editing),data,time()+3600))


def begin(key):
    with database() as db:
        db.execute("UPDATE tasks SET attempts=attempts+1 WHERE token=?", (key,))
        data, editing, attempts = db.execute(
            "SELECT payload,editing,attempts FROM tasks WHERE token=?", (key,)).fetchone()
        return data, bool(editing), attempts


def finish(key, data, headers):
    expires = time()+TTL
    with database() as db:
        db.execute("UPDATE tasks SET payload=?, metadata=?, expires=? WHERE token=?",
                   (data,json.dumps(headers),expires,key))
    return expires


def restore():
    with database() as db:
        db.execute("DELETE FROM tasks WHERE expires<=?", (time(),))
        return db.execute("SELECT token,metadata,expires,length(payload) FROM tasks ORDER BY created").fetchall()


def read(key):
    with database() as db:
        row = db.execute("SELECT payload FROM tasks WHERE token=? AND expires>?", (key,time())).fetchone()
        return row[0] if row else None


def remove(key):
    with database() as db:
        db.execute("DELETE FROM tasks WHERE token=?", (key,))
