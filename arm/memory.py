"""Долговременная память АРМ: факты о пользователе, история диалога, состояние."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional


class Memory:
    def __init__(self, db_path: Path | str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(db_path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        with self._lock, self._db:
            self._db.executescript(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dialog (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    role TEXT NOT NULL,          -- user | assistant
                    text TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    # ── факты (долговременная память) ──
    def add_fact(self, text: str) -> bool:
        text = (text or "").strip()
        if not text:
            return False
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO facts (text, created_at) VALUES (?, ?)",
                (text, time.time()))
            return cur.rowcount > 0

    def facts(self) -> list[str]:
        with self._lock:
            rows = self._db.execute("SELECT text FROM facts ORDER BY id").fetchall()
        return [r["text"] for r in rows]

    def forget(self, text: str = "") -> int:
        with self._lock, self._db:
            if text:
                cur = self._db.execute("DELETE FROM facts WHERE text LIKE ?",
                                       (f"%{text}%",))
            else:
                cur = self._db.execute("DELETE FROM facts")
            return cur.rowcount

    # ── история диалога ──
    def add_dialog(self, role: str, text: str) -> None:
        if not text:
            return
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO dialog (role, text, created_at) VALUES (?, ?, ?)",
                (role, text, time.time()))
            # держим не больше 500 реплик в истории
            self._db.execute(
                """DELETE FROM dialog WHERE id NOT IN
                   (SELECT id FROM dialog ORDER BY id DESC LIMIT 500)""")

    def dialog(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._db.execute(
                "SELECT role, text FROM dialog ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [{"role": r["role"], "text": r["text"]} for r in reversed(rows)]

    # ── состояние (текущий режим и т.п.) ──
    def get_state(self, key: str, default: Any = None) -> Any:
        with self._lock:
            row = self._db.execute("SELECT value FROM state WHERE key=?",
                                   (key,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (json.JSONDecodeError, TypeError):
            return row["value"]

    def set_state(self, key: str, value: Any) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, json.dumps(value, ensure_ascii=False)))

    def clear_dialog(self) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM dialog")

    def close(self) -> None:
        with self._lock:
            self._db.close()
