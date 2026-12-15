"""SQLite storage for conversations in a single local workspace."""
from contextlib import contextmanager
from pathlib import Path
import json
import sqlite3
from uuid import uuid4

from .llm import context_window


class SessionConflict(ValueError):
    pass


class Sessions:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def initialize(self):
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL,
                    updated TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL, question TEXT NOT NULL,
                    state TEXT NOT NULL CHECK (state IN ('running','completed','failed','interrupted')),
                    result TEXT, UNIQUE(session_id, position),
                    CHECK ((state = 'completed') = (result IS NOT NULL))
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_turn ON turns(session_id) WHERE state = 'running';
                UPDATE turns SET state = 'interrupted' WHERE state = 'running';
            """)

    def create(self):
        identifier = uuid4().hex
        with self.connect() as db:
            db.execute("INSERT INTO sessions(id, title) VALUES (?, '新会话')", (identifier,))
        return self.get(identifier)

    def list(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("SELECT * FROM sessions ORDER BY updated DESC, rowid DESC")]

    def get(self, identifier):
        with self.connect() as db:
            db.execute("BEGIN")
            session = db.execute("SELECT * FROM sessions WHERE id=?", (identifier,)).fetchone()
            if not session:
                raise LookupError("会话不存在。")
            turns = [self.unpack(row) for row in db.execute(
                "SELECT id, question, state, result FROM turns WHERE session_id=? ORDER BY position", (identifier,))]
            return {**dict(session), "turns": turns}

    @staticmethod
    def unpack(row):
        turn = dict(row)
        turn["result"] = json.loads(turn["result"]) if turn["result"] else None
        return turn

    def delete(self, identifier):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM turns WHERE session_id=? AND state='running'", (identifier,)).fetchone():
                raise SessionConflict("请先停止当前回答。")
            if not db.execute("DELETE FROM sessions WHERE id=?", (identifier,)).rowcount:
                raise LookupError("会话不存在。")

    def begin(self, identifier, question, retry=None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sessions WHERE id=?", (identifier,)).fetchone():
                raise LookupError("会话不存在。")
            if db.execute("SELECT 1 FROM turns WHERE session_id=? AND state='running'", (identifier,)).fetchone():
                raise SessionConflict("该会话已有正在生成的回答。")
            if retry:
                previous = db.execute("SELECT * FROM turns WHERE session_id=? AND id=?", (identifier, retry)).fetchone()
                if not previous:
                    raise LookupError("消息不存在。")
                question, position = previous["question"], previous["position"]
                db.execute("DELETE FROM turns WHERE id=?", (retry,))
            else:
                position = db.execute("SELECT COALESCE(MAX(position), 0)+1 FROM turns WHERE session_id=?",
                                      (identifier,)).fetchone()[0]
            rows = db.execute("""
                SELECT question,result FROM turns WHERE session_id=? AND position<? AND state='completed'
                ORDER BY position DESC LIMIT 3
            """, (identifier, position)).fetchall()
            history = []
            for previous in reversed(rows):
                result = json.loads(previous["result"])
                history.extend(({"role": "user", "content": previous["question"]},
                                {"role": "assistant", "content": result["answer"]}))
            turn = uuid4().hex
            db.execute("INSERT INTO turns VALUES (?, ?, ?, ?, 'running', NULL)", (turn, identifier, position, question))
            db.execute("""
                UPDATE sessions SET title=CASE WHEN ?=1 THEN ? ELSE title END,
                updated=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=?
            """, (position, question[:42], identifier))
            return turn, question, context_window(history)

    def finish(self, identifier, turn, state, result=None):
        with self.connect() as db:
            return bool(db.execute("""
                UPDATE turns SET state=?, result=? WHERE session_id=? AND id=? AND state='running'
            """, (state, json.dumps(result, ensure_ascii=False) if result is not None else None,
                  identifier, turn)).rowcount)

    def running(self, identifier, turn):
        with self.connect() as db:
            return bool(db.execute("SELECT 1 FROM turns WHERE session_id=? AND id=? AND state='running'",
                                   (identifier, turn)).fetchone())
