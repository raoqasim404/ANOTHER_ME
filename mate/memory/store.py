"""Persistent, searchable memory backed by SQLite (no vector service required).

MATE keeps an auditable fact/episode store on the user's machine. Vector search can
be added later; this first version intentionally stays lightweight and robust.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

from mate.config import settings

OWNER_PROFILE_FACTS = (
    (
        "My long-term vision for MATE is a local-first, voice-first personal agent that can remember context I choose to share and perform useful computer and internet tasks with my permission. Wake-word, 24/7 availability, phone access, meetings, and broad desktop/account automation are goals to build carefully, not current capabilities.",
        "project",
    ),
    (
        "I want MATE to improve through research, measured testing, and real capabilities; it should be fast, reliable, and honest about limitations rather than claiming superhuman ability.",
        "preference",
    ),
)


class MemoryStore:
    def __init__(self, db_path: str | Path | None = None) -> None:
        self.path = Path(db_path or settings.mate_memory_db)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def _init_db(self) -> None:
        with self._lock, self._connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("""CREATE TABLE IF NOT EXISTS facts (
                id INTEGER PRIMARY KEY, fact TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'general',
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, role TEXT NOT NULL,
                content TEXT NOT NULL, created_at TEXT NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_conv_session ON conversations(session_id, id)")
            c.execute("""CREATE TABLE IF NOT EXISTS activity (
                id INTEGER PRIMARY KEY, session_id TEXT NOT NULL, event TEXT NOT NULL,
                tool_name TEXT NOT NULL DEFAULT '', correlation_id TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL)""")
            c.execute("CREATE INDEX IF NOT EXISTS idx_activity_session ON activity(session_id, id DESC)")
            c.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
                fact, category, content='facts', content_rowid='id')""")
            c.execute("""CREATE TRIGGER IF NOT EXISTS facts_ai AFTER INSERT ON facts BEGIN
                INSERT INTO facts_fts(rowid, fact, category) VALUES (new.id, new.fact, new.category); END""")
            c.execute("""CREATE TRIGGER IF NOT EXISTS facts_ad AFTER DELETE ON facts BEGIN
                INSERT INTO facts_fts(facts_fts, rowid, fact, category) VALUES('delete', old.id, old.fact, old.category); END""")
            c.execute("""CREATE TRIGGER IF NOT EXISTS facts_au AFTER UPDATE ON facts BEGIN
                INSERT INTO facts_fts(facts_fts, rowid, fact, category) VALUES('delete', old.id, old.fact, old.category);
                INSERT INTO facts_fts(rowid, fact, category) VALUES (new.id, new.fact, new.category); END""")

    def seed_owner_profile(self) -> None:
        """Save only the project goals the owner explicitly supplied, once per fact."""
        with self._lock, self._connect() as c:
            for fact, category in OWNER_PROFILE_FACTS:
                exists = c.execute(
                    "SELECT 1 FROM facts WHERE fact=? AND category=? LIMIT 1", (fact, category)
                ).fetchone()
                if exists:
                    continue
                now = self._now()
                c.execute(
                    "INSERT INTO facts(fact, category, created_at, updated_at) VALUES(?,?,?,?)",
                    (fact, category, now, now),
                )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def add_fact(self, fact: str, category: str = "general") -> int:
        fact = fact.strip()
        if not fact:
            raise ValueError("A memory fact cannot be empty")
        now = self._now()
        with self._lock, self._connect() as c:
            cur = c.execute("INSERT INTO facts(fact, category, created_at, updated_at) VALUES(?,?,?,?)", (fact, category, now, now))
            return int(cur.lastrowid)

    def recall(self, query: str, limit: int = 8) -> list[dict]:
        query = query.strip()
        if not query:
            return self.recent_facts(limit)
        # FTS5 syntax can reject punctuation / natural-language questions. Fall back to token matching.
        terms = [x.replace('"', '""') for x in query.split() if len(x) > 1][:8]
        with self._lock, self._connect() as c:
            if terms:
                fts_query = " OR ".join(f'"{t}"' for t in terms)
                try:
                    rows = c.execute("""SELECT f.id, f.fact, f.category, f.created_at
                        FROM facts_fts JOIN facts f ON f.id=facts_fts.rowid
                        WHERE facts_fts MATCH ? ORDER BY rank LIMIT ?""", (fts_query, limit)).fetchall()
                    if rows:
                        return [dict(r) for r in rows]
                except sqlite3.OperationalError:
                    pass
            like = f"%{query[:100]}%"
            rows = c.execute("SELECT id, fact, category, created_at FROM facts WHERE fact LIKE ? OR category LIKE ? ORDER BY id DESC LIMIT ?", (like, like, limit)).fetchall()
            return [dict(r) for r in rows]

    def recent_facts(self, limit: int = 20) -> list[dict]:
        with self._lock, self._connect() as c:
            rows = c.execute("SELECT id, fact, category, created_at FROM facts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
            return [dict(r) for r in rows]

    def add_message(self, session_id: str, role: str, content: str) -> None:
        with self._lock, self._connect() as c:
            c.execute("INSERT INTO conversations(session_id, role, content, created_at) VALUES(?,?,?,?)", (session_id, role, content, self._now()))

    def history(self, session_id: str, limit: int = 30) -> list[dict]:
        with self._lock, self._connect() as c:
            rows = c.execute("SELECT role, content, created_at FROM conversations WHERE session_id=? ORDER BY id DESC LIMIT ?", (session_id, limit)).fetchall()
            return [dict(r) for r in reversed(rows)]

    def add_activity(
        self, session_id: str, event: str, tool_name: str = "", correlation_id: str = ""
    ) -> None:
        """Record tool/approval metadata only; never persist prompts, arguments, or results."""
        allowed_events = {
            "approval_requested", "approval_approved", "approval_rejected",
            "approval_expired", "tool_started", "tool_succeeded", "tool_failed",
        }
        if event not in allowed_events:
            raise ValueError("Unsupported activity event")
        with self._lock, self._connect() as c:
            c.execute(
                "INSERT INTO activity(session_id, event, tool_name, correlation_id, created_at) "
                "VALUES(?,?,?,?,?)",
                (session_id, event, tool_name[:100], correlation_id[:64], self._now()),
            )

    def recent_activity(self, session_id: str, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self._lock, self._connect() as c:
            rows = c.execute(
                "SELECT event, tool_name, created_at FROM activity "
                "WHERE session_id=? ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
            return [dict(row) for row in reversed(rows)]

    def close(self) -> None:
        """Connections are short-lived; retained for interface symmetry."""


store = MemoryStore()
