"""SQLite storage and audit invariants."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, password TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('Author','QA Reviewer','Admin'))
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS urs (
 id INTEGER PRIMARY KEY, title TEXT NOT NULL, author INTEGER NOT NULL REFERENCES users(id), created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requirements (
 urs_id INTEGER NOT NULL REFERENCES urs(id), ref TEXT NOT NULL, title TEXT NOT NULL, acceptance TEXT NOT NULL,
 PRIMARY KEY(urs_id,ref)
);
CREATE TABLE IF NOT EXISTS drafts (
 id INTEGER PRIMARY KEY, urs_id INTEGER NOT NULL REFERENCES urs(id), author INTEGER NOT NULL REFERENCES users(id),
 created TEXT NOT NULL, mode TEXT NOT NULL, model TEXT, prompt_version TEXT NOT NULL,
 provenance TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS risks (
 draft_id INTEGER NOT NULL REFERENCES drafts(id), ref TEXT NOT NULL, priority TEXT NOT NULL, rationale TEXT NOT NULL,
 PRIMARY KEY(draft_id,ref)
);
CREATE TABLE IF NOT EXISTS scripts (
 draft_id INTEGER NOT NULL REFERENCES drafts(id), ref TEXT NOT NULL, test_id TEXT NOT NULL,
 scenario TEXT NOT NULL, instructions TEXT NOT NULL, expected TEXT NOT NULL, PRIMARY KEY(draft_id,test_id)
);
CREATE TABLE IF NOT EXISTS approvals (
 draft_id INTEGER PRIMARY KEY REFERENCES drafts(id), reviewer INTEGER NOT NULL REFERENCES users(id),
 at TEXT NOT NULL, note TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_events (
 sequence INTEGER PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL,
 details TEXT NOT NULL, previous TEXT NOT NULL, digest TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS approval_no_update BEFORE UPDATE ON approvals
 BEGIN SELECT RAISE(ABORT,'approvals are append-only'); END;
CREATE TRIGGER IF NOT EXISTS approval_no_delete BEFORE DELETE ON approvals
 BEGIN SELECT RAISE(ABORT,'approvals are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_events
 BEGIN SELECT RAISE(ABORT,'audit events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_events
 BEGIN SELECT RAISE(ABORT,'audit events are append-only'); END;
"""

def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")

def canonical(payload):
    return json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def digest(payload):
    return sha256(canonical(payload).encode()).hexdigest()

def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA recursive_triggers=ON")
    return db

def initialize(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
    finally:
        db.close()

@contextmanager
def session(path, *, write=False):
    db = connect(path)
    try:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def append(db, actor, action, details):
    head = db.execute("SELECT sequence,digest FROM audit_events ORDER BY sequence DESC LIMIT 1").fetchone()
    entry = dict(sequence=head["sequence"] + 1 if head else 1, at=now(), actor=actor,
                 action=action, details=canonical(details), previous=head["digest"] if head else "")
    db.execute("""INSERT INTO audit_events(sequence,at,actor,action,details,previous,digest)
                  VALUES(:sequence,:at,:actor,:action,:details,:previous,:digest)""",
               {**entry, "digest":digest(entry)})

def verify(db):
    previous = ""
    count = 0
    for count, event in enumerate(db.execute("SELECT * FROM audit_events ORDER BY sequence"), 1):
        entry = dict(event)
        stored = entry.pop("digest")
        if entry["sequence"] != count or entry["previous"] != previous or digest(entry) != stored:
            return dict(valid=False, count=count, failed_sequence=entry["sequence"])
        previous = stored
    return dict(valid=True, count=count, head=previous)
