"""Thread-safe SQLite3 persistence layer for GramSentry moderation state & audit logs."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

from .config import default_config, validate_policy

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT DEFAULT '',
    first_name TEXT DEFAULT '',
    last_seen REAL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS warnings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    reason TEXT DEFAULT '',
    issuer_id INTEGER DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_warnings_chat_user ON warnings(chat_id, user_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    chat_title TEXT DEFAULT '',
    user_id INTEGER DEFAULT 0,
    username TEXT DEFAULT '',
    action TEXT NOT NULL,
    risk_score INTEGER DEFAULT 0,
    reasons TEXT DEFAULT '[]',
    snippet TEXT DEFAULT '',
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at DESC);

CREATE TABLE IF NOT EXISTS chat_policies (
    chat_id INTEGER PRIMARY KEY,
    policy_json TEXT NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_captchas (
    chat_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    expected_answer TEXT NOT NULL,
    message_id INTEGER DEFAULT 0,
    expires_at REAL NOT NULL,
    PRIMARY KEY (chat_id, user_id)
);

CREATE TABLE IF NOT EXISTS counters (
    chat_id INTEGER NOT NULL,
    metric TEXT NOT NULL,
    value INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (chat_id, metric)
);
"""


class ModerationDB:
    """Thread-safe SQLite wrapper using WAL mode and strictly parameterized queries."""

    def __init__(self, path: str = "gramsentry.db") -> None:
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL;")
            self._conn.execute("PRAGMA busy_timeout=5000;")
            self._conn.executescript(SCHEMA_SQL)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def upsert_user(self, user_id: int, username: str = "", first_name: str = "") -> None:
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO users(user_id, username, first_name, last_seen)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = CASE WHEN excluded.username != '' THEN excluded.username ELSE users.username END,
                    first_name = CASE WHEN excluded.first_name != '' THEN excluded.first_name ELSE users.first_name END,
                    last_seen = excluded.last_seen
                """,
                (int(user_id), (username or "").lstrip("@"), first_name or "", now),
            )
            self._conn.commit()

    def find_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        clean = (username or "").strip().lstrip("@").lower()
        if not clean:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT user_id, username, first_name, last_seen FROM users WHERE lower(username) = ?",
                (clean,),
            ).fetchone()
        return dict(row) if row else None

    def inc_metric(self, chat_id: int, metric: str, amount: int = 1) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO counters(chat_id, metric, value) VALUES(?, ?, ?)
                ON CONFLICT(chat_id, metric) DO UPDATE SET value = counters.value + excluded.value
                """,
                (int(chat_id), metric, int(amount)),
            )
            self._conn.commit()

    def add_warning(self, chat_id: int, user_id: int, reason: str, issuer_id: int = 0) -> int:
        now = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO warnings(chat_id, user_id, reason, issuer_id, created_at) VALUES(?, ?, ?, ?, ?)",
                (int(chat_id), int(user_id), (reason or "")[:300], int(issuer_id), now),
            )
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM warnings WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            ).fetchone()
            self._conn.commit()
            return int(row["cnt"])

    def get_warning_count(self, chat_id: int, user_id: int) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM warnings WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            ).fetchone()
            return int(row["cnt"])

    def clear_warnings(self, chat_id: int, user_id: int, only_one: bool = False) -> int:
        with self._lock:
            if only_one:
                row = self._conn.execute(
                    "SELECT id FROM warnings WHERE chat_id = ? AND user_id = ? ORDER BY id DESC LIMIT 1",
                    (int(chat_id), int(user_id)),
                ).fetchone()
                if row:
                    self._conn.execute("DELETE FROM warnings WHERE id = ?", (row["id"],))
            else:
                self._conn.execute(
                    "DELETE FROM warnings WHERE chat_id = ? AND user_id = ?",
                    (int(chat_id), int(user_id)),
                )
            rem = self._conn.execute(
                "SELECT COUNT(*) AS cnt FROM warnings WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            ).fetchone()
            self._conn.commit()
            return int(rem["cnt"])

    def get_policy(self, chat_id: int, fallback: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        with self._lock:
            row = self._conn.execute(
                "SELECT policy_json FROM chat_policies WHERE chat_id = ?",
                (int(chat_id),),
            ).fetchone()
        if row:
            try:
                return validate_policy(json.loads(row["policy_json"]))
            except (ValueError, json.JSONDecodeError):
                pass
        return validate_policy(fallback if fallback is not None else default_config())

    def set_policy(self, chat_id: int, policy: Dict[str, Any]) -> Dict[str, Any]:
        clean = validate_policy(policy)
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO chat_policies(chat_id, policy_json, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(chat_id) DO UPDATE SET
                    policy_json = excluded.policy_json,
                    updated_at = excluded.updated_at
                """,
                (int(chat_id), json.dumps(clean, ensure_ascii=False), now),
            )
            self._conn.commit()
        return clean

    def log_action(
        self,
        chat_id: int,
        action: str,
        user_id: int = 0,
        username: str = "",
        chat_title: str = "",
        risk_score: int = 0,
        reasons: Optional[List[str]] = None,
        snippet: str = "",
        created_at: Optional[float] = None,
    ) -> int:
        ts = float(created_at if created_at is not None else time.time())
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO audit_log(chat_id, chat_title, user_id, username, action, risk_score, reasons, snippet, created_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(chat_id),
                    (chat_title or "")[:120],
                    int(user_id),
                    (username or "").lstrip("@")[:80],
                    (action or "INFO").upper()[:32],
                    int(max(0, min(100, risk_score))),
                    json.dumps(list(reasons or []), ensure_ascii=False),
                    (snippet or "").replace("\n", " ")[:220],
                    ts,
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def get_logs(
        self,
        limit: int = 50,
        action: str = "",
        search: str = "",
        chat_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        lim = max(1, min(500, int(limit)))
        clauses = []
        params: List[Any] = []
        if action:
            clauses.append("upper(action) = upper(?)")
            params.append(action.strip())
        if chat_id is not None:
            clauses.append("chat_id = ?")
            params.append(int(chat_id))
        if search:
            like = f"%{search.strip().lower()}%"
            clauses.append("(lower(username) LIKE ? OR lower(snippet) LIKE ? OR lower(reasons) LIKE ?)")
            params.extend([like, like, like])
        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM audit_log {where} ORDER BY created_at DESC, id DESC LIMIT ?"
        params.append(lim)
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d["reasons"] = json.loads(d["reasons"])
            except (ValueError, json.JSONDecodeError):
                d["reasons"] = []
            out.append(d)
        return out

    def create_captcha(
        self,
        chat_id: int,
        user_id: int,
        expected_answer: str,
        message_id: int,
        timeout_sec: int = 120,
    ) -> None:
        exp = time.time() + max(15, int(timeout_sec))
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO pending_captchas(chat_id, user_id, expected_answer, message_id, expires_at)
                VALUES(?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    expected_answer = excluded.expected_answer,
                    message_id = excluded.message_id,
                    expires_at = excluded.expires_at
                """,
                (int(chat_id), int(user_id), str(expected_answer), int(message_id), exp),
            )
            self._conn.commit()

    def get_captcha(self, chat_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM pending_captchas WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            ).fetchone()
        return dict(row) if row else None

    def delete_captcha(self, chat_id: int, user_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "DELETE FROM pending_captchas WHERE chat_id = ? AND user_id = ?",
                (int(chat_id), int(user_id)),
            )
            self._conn.commit()

    def expired_captchas(self, now: Optional[float] = None) -> List[Dict[str, Any]]:
        ts = float(now if now is not None else time.time())
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM pending_captchas WHERE expires_at <= ?",
                (ts,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_stats(self, chat_id: Optional[int] = None) -> Dict[str, Any]:
        with self._lock:
            if chat_id is not None:
                c_rows = self._conn.execute(
                    "SELECT metric, value FROM counters WHERE chat_id = ?",
                    (int(chat_id),),
                ).fetchall()
                w_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM warnings WHERE chat_id = ?",
                    (int(chat_id),),
                ).fetchone()["cnt"]
                p_cnt = self._conn.execute(
                    "SELECT COUNT(*) AS cnt FROM pending_captchas WHERE chat_id = ?",
                    (int(chat_id),),
                ).fetchone()["cnt"]
                a_rows = self._conn.execute(
                    "SELECT action, COUNT(*) AS cnt FROM audit_log WHERE chat_id = ? GROUP BY action",
                    (int(chat_id),),
                ).fetchall()
                top_rows = self._conn.execute(
                    """
                    SELECT w.user_id, COALESCE(u.username, '') AS username, COUNT(*) AS warns
                    FROM warnings w LEFT JOIN users u ON u.user_id = w.user_id
                    WHERE w.chat_id = ?
                    GROUP BY w.user_id ORDER BY warns DESC LIMIT 5
                    """,
                    (int(chat_id),),
                ).fetchall()
            else:
                c_rows = self._conn.execute(
                    "SELECT metric, SUM(value) AS value FROM counters GROUP BY metric"
                ).fetchall()
                w_cnt = self._conn.execute("SELECT COUNT(*) AS cnt FROM warnings").fetchone()["cnt"]
                p_cnt = self._conn.execute("SELECT COUNT(*) AS cnt FROM pending_captchas").fetchone()["cnt"]
                a_rows = self._conn.execute(
                    "SELECT action, COUNT(*) AS cnt FROM audit_log GROUP BY action"
                ).fetchall()
                top_rows = self._conn.execute(
                    """
                    SELECT w.user_id, COALESCE(u.username, '') AS username, COUNT(*) AS warns
                    FROM warnings w LEFT JOIN users u ON u.user_id = w.user_id
                    GROUP BY w.user_id ORDER BY warns DESC LIMIT 5
                    """
                ).fetchall()

        counters = {r["metric"]: int(r["value"] or 0) for r in c_rows}
        action_counts = {r["action"]: int(r["cnt"]) for r in a_rows}
        scanned = counters.get("scanned", 0)
        flagged = sum(v for k, v in action_counts.items() if k in ("DELETE", "WARN", "MUTE", "BAN", "KICK"))
        block_rate = round((flagged * 100.0 / scanned), 1) if scanned > 0 else 0.0

        return {
            "scanned": scanned,
            "flagged": flagged,
            "block_rate": block_rate,
            "active_warnings": int(w_cnt),
            "pending_captchas": int(p_cnt),
            "raid_alerts": counters.get("raid_alerts", 0),
            "captcha_passed": counters.get("captcha_passed", 0),
            "actions_by_type": action_counts,
            "top_warned": [dict(r) for r in top_rows],
        }
